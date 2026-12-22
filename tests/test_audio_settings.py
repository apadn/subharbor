"""音频工具与设置存储测试。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import audio  # noqa: E402
from app.audio import AudioAborted, AudioError, format_duration, parse_media_info, split_wav, wav_duration  # noqa: E402
from app.config import Settings, SettingsStore, env_overrides, resolved_model_dir  # noqa: E402
from app.db import init_db  # noqa: E402
from tests.conftest import write_wav  # noqa: E402

SAMPLE_FFMPEG_STDERR = """
Input #0, matroska,webm, from 'movie.mkv':
  Metadata:
    title           : Movie
  Duration: 01:47:32.25, start: 0.000000, bitrate: 5120 kb/s
  Stream #0:0: Video: h264 (High), yuv420p(progressive), 1920x1080 [SAR 1:1 DAR 16:9], 23.98 fps
  Stream #0:1(jpn): Audio: aac (LC), 48000 Hz, stereo, fltp (default)
  Stream #0:2(chi): Audio: ac3, 48000 Hz, 5.1(side), fltp
"""


class TestMediaInfoParsing:
    def test_parse_duration_and_streams(self):
        info = parse_media_info(SAMPLE_FFMPEG_STDERR)
        assert info.duration == pytest.approx(1 * 3600 + 47 * 60 + 32.25)
        assert info.has_audio and info.has_video and info.audio_streams == 2

    def test_parse_no_audio(self):
        text = "Input #0, mov,mp4, from 'x.mp4':\n  Duration: 00:02:05.00, start: 0.000000\n  Stream #0:0: Video: h264\n"
        info = parse_media_info(text)
        assert info.duration == pytest.approx(125.0)
        assert info.has_audio is False and info.has_video is True

    def test_parse_garbage(self):
        info = parse_media_info("x.mkv: Invalid data found when processing input")
        assert info.duration == 0.0 and info.has_audio is False

    def test_format_duration(self):
        assert format_duration(0) == "00:00"
        assert format_duration(59.6) == "01:00"
        assert format_duration(3725) == "1:02:05"


class TestWavSplitting:
    def test_split_and_resume(self, tmp_path):
        wav = tmp_path / "audio.wav"
        write_wav(wav, 130.0)
        out = tmp_path / "chunks"
        files = split_wav(str(wav), str(out), 60)
        assert [Path(f).name for f in files] == ["chunk_0000.wav", "chunk_0001.wav", "chunk_0002.wav"]
        durations = [wav_duration(f) for f in files]
        assert durations == pytest.approx([60.0, 60.0, 10.0], abs=0.01)

        # 再次切分：完整分块保持不变（可续传）
        mtimes = [Path(f).stat().st_mtime_ns for f in files]
        time.sleep(0.02)
        files2 = split_wav(str(wav), str(out), 60)
        assert [Path(f).stat().st_mtime_ns for f in files2] == mtimes

        # 损坏的分块会被重新生成
        Path(files[1]).write_bytes(b"broken")
        time.sleep(0.02)
        files3 = split_wav(str(wav), str(out), 60)
        assert wav_duration(files3[1]) == pytest.approx(60.0, abs=0.01)
        assert Path(files3[0]).stat().st_mtime_ns == mtimes[0]

    def test_split_invalid_wav(self, tmp_path):
        bad = tmp_path / "bad.wav"
        bad.write_bytes(b"not a wav")
        with pytest.raises((wave.Error, EOFError)):
            split_wav(str(bad), str(tmp_path / "out"), 60)


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


FFMPEG = _find_ffmpeg()


@pytest.mark.skipif(FFMPEG is None, reason="本机没有可用的 ffmpeg 二进制")
class TestRealFfmpeg:
    def test_probe_extract_split(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SUBHARBOR_FFMPEG_BIN", FFMPEG)
        video = tmp_path / "clip.mp4"
        subprocess.run(
            [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10:duration=7",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=7", "-c:v", "mpeg4", "-c:a", "aac",
             "-shortest", str(video)],
            check=True, timeout=60,
        )
        info = audio.probe_media(str(video))
        assert info.has_audio and info.duration == pytest.approx(7.0, abs=0.5)
        wav = tmp_path / "work" / "audio.wav"
        audio.extract_audio(str(video), str(wav))
        assert wav.exists() and wav.stat().st_size > 44
        assert wav_duration(str(wav)) == pytest.approx(7.0, abs=0.5)
        chunks = split_wav(str(wav), str(tmp_path / "work" / "chunks"), 3)
        assert len(chunks) == 3
        assert sum(wav_duration(c) for c in chunks) == pytest.approx(wav_duration(str(wav)), abs=0.01)

    def test_no_audio_video(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SUBHARBOR_FFMPEG_BIN", FFMPEG)
        video = tmp_path / "silent.mp4"
        subprocess.run(
            [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10:duration=3",
             "-c:v", "mpeg4", str(video)],
            check=True, timeout=60,
        )
        info = audio.probe_media(str(video))
        assert info.has_audio is False and info.duration == pytest.approx(3.0, abs=0.5)
        with pytest.raises(AudioError):
            audio.extract_audio(str(video), str(tmp_path / "out.wav"))

    def test_probe_missing_file(self):
        with pytest.raises(AudioError):
            audio.probe_media("Z:/definitely/missing.mkv")


class TestSettings:
    def _store(self, tmp_path, environ=None) -> SettingsStore:
        db_path = str(tmp_path / "test.db")
        init_db(db_path)
        return SettingsStore(db_path, environ=environ if environ is not None else {})

    def test_defaults(self, tmp_path):
        s = self._store(tmp_path).load()
        assert s.media_roots == [os.path.normpath("/media")]
        assert s.whisper_model == "small" and s.whisper_compute_type == "int8"
        assert s.translator_backend == "ollama" and s.translator_model == "qwen2.5:1.5b-instruct"
        assert s.output_suffix == ".zh.srt" and s.max_concurrent_tasks == 1

    def test_save_and_reload(self, tmp_path):
        store = self._store(tmp_path)
        updated = store.save({"translator_model": "qwen3:1.7b", "max_concurrent_tasks": 2, "media_roots": ["/a/", "/a", "/b"]})
        assert updated.translator_model == "qwen3:1.7b" and updated.max_concurrent_tasks == 2
        assert updated.media_roots == [os.path.normpath("/a"), os.path.normpath("/b")]
        assert store.load().max_concurrent_tasks == 2
        # 新 store 读同一库
        assert self._store(tmp_path).load().translator_model == "qwen3:1.7b"

    @pytest.mark.parametrize("patch", [
        {"output_suffix": "zh.srt"},
        {"output_suffix": ".zh.txt"},
        {"output_suffix": "../x.srt"},
        {"translator_base_url": "ftp://x"},
        {"max_concurrent_tasks": 99},
        {"chunk_seconds": 10},
        {"whisper_model": "  "},
        {"translator_backend": "cloud"},
    ])
    def test_invalid_values_rejected(self, tmp_path, patch):
        with pytest.raises(Exception):
            self._store(tmp_path).save(patch)

    def test_unknown_key_rejected(self, tmp_path):
        with pytest.raises(ValueError):
            self._store(tmp_path).save({"nope": 1})

    def test_env_overrides_and_lock(self, tmp_path):
        environ = {"SUBHARBOR_WHISPER_MODEL": "base", "SUBHARBOR_MEDIA_ROOTS": "/m1,/m2", "SUBHARBOR_WHISPER_VAD": "false"}
        store = self._store(tmp_path, environ=environ)
        s = store.load()
        assert s.whisper_model == "base" and s.media_roots == [os.path.normpath("/m1"), os.path.normpath("/m2")] and s.whisper_vad is False
        assert store.env_locked() == ["media_roots", "whisper_model", "whisper_vad"]
        # 被环境变量锁定的字段不接受界面修改，但其他字段可以
        s2 = store.save({"whisper_model": "tiny", "max_concurrent_tasks": 3})
        assert s2.whisper_model == "base" and s2.max_concurrent_tasks == 3
        # 移除环境变量后恢复为数据库中的历史值（whisper_model 没被写入 base）
        store._environ = {}
        assert store.load().whisper_model == "small"
        assert store.load().max_concurrent_tasks == 3

    def test_env_override_parse_errors(self):
        with pytest.raises(ValueError):
            env_overrides({"SUBHARBOR_CHUNK_SECONDS": "abc"})

    def test_resolved_model_dir(self):
        s = Settings()
        assert resolved_model_dir(s, "/data") == os.path.join("/data", "models", "whisper")
        s2 = s.model_copy(update={"whisper_model_dir": "/models/w"})
        assert resolved_model_dir(s2, "/data") == os.path.normpath("/models/w")


class TestRunFfmpeg:
    def test_progress_reported_with_heavy_stderr(self):
        # 旧实现用管道且不读取，stderr 写满 64KB 就会卡死
        script = (
            "import sys, time\n"
            "for i in range(4000):\n"
            "    sys.stderr.write('bad packet %d %s\\n' % (i, 'x' * 80))\n"
            "sys.stderr.flush()\n"
            "sys.stdout.write('out_time_us=1000000\\n'); sys.stdout.flush()\n"
            "time.sleep(0.05)\n"
            "sys.stdout.write('out_time_us=4000000\\n'); sys.stdout.flush()\n"
            "sys.stdout.write('progress=end\\n'); sys.stdout.flush()\n"
            "time.sleep(0.8)\n"
        )
        progress: list[float] = []
        audio.run_ffmpeg(
            [sys.executable, "-c", script], timeout=30,
            on_progress=progress.append, total_duration=10.0, stall_timeout=5.0,
        )
        assert progress == [0.1, 1.0]

    def test_nonzero_exit_reports_stderr_tail(self):
        script = "import sys; sys.stderr.write('boom detail\\n'); sys.exit(2)"
        with pytest.raises(AudioError, match="boom detail"):
            audio.run_ffmpeg([sys.executable, "-c", script], timeout=30)

    def test_stall_detection_aborts_silent_process(self):
        script = "import time; time.sleep(10)"
        started = time.monotonic()
        with pytest.raises(AudioError, match="没有任何进展"):
            audio.run_ffmpeg(
                [sys.executable, "-c", script], timeout=30,
                on_progress=lambda frac: None, total_duration=10.0, stall_timeout=0.6,
            )
        assert time.monotonic() - started < 6

    def test_abort_check_kills_process(self):
        script = "import time; print('start', flush=True); time.sleep(10)"
        calls = {"n": 0}

        def abort_check():
            calls["n"] += 1
            return "cancel" if calls["n"] > 2 else None

        with pytest.raises(AudioAborted):
            audio.run_ffmpeg(
                [sys.executable, "-c", script], timeout=30,
                abort_check=abort_check, on_progress=lambda frac: None,
                total_duration=10.0, stall_timeout=5.0,
            )


class TestExtractAudioRobustness:
    def test_command_requests_progress_and_tolerates_corrupt_packets(self, tmp_path, monkeypatch):
        seen: list[list[str]] = []
        target = tmp_path / "audio.wav"

        def fake_run(cmd, **kwargs):
            seen.append(list(cmd))
            write_wav(Path(cmd[-1]), 2.0)

        monkeypatch.setattr(audio, "run_ffmpeg", fake_run)
        audio.extract_audio("movie.mkv", str(target))
        cmd = seen[0]
        assert "-progress" in cmd and cmd[cmd.index("-progress") + 1] == "pipe:1"
        assert "-nostats" in cmd
        assert "-err_detect" in cmd and cmd[cmd.index("-err_detect") + 1] == "ignore_err"
        assert "+discardcorrupt" in cmd
        # 坏帧或时间戳空洞必须补静音，否则后续字幕整体提前
        assert "-af" in cmd and "aresample=async=1:first_pts=0" in cmd[cmd.index("-af") + 1]
        assert target.exists()

    def test_partial_audio_kept_when_ffmpeg_exits_nonzero(self, tmp_path, monkeypatch):
        target = tmp_path / "audio.wav"

        def fake_run(cmd, **kwargs):
            write_wav(Path(cmd[-1]), 2.0)
            raise audio.FfmpegProcessError("ffmpeg 处理失败：Invalid data found")

        monkeypatch.setattr(audio, "run_ffmpeg", fake_run)
        result = audio.extract_audio("movie.mkv", str(target))
        assert result == str(target)
        assert wav_duration(result) == pytest.approx(2.0, abs=0.05)

    def test_error_raised_when_partial_output_empty(self, tmp_path, monkeypatch):
        target = tmp_path / "audio.wav"

        def fake_run(cmd, **kwargs):
            raise audio.FfmpegProcessError("ffmpeg 处理失败：No such stream")

        monkeypatch.setattr(audio, "run_ffmpeg", fake_run)
        with pytest.raises(audio.FfmpegProcessError):
            audio.extract_audio("movie.mkv", str(target))
        assert not target.exists()

    def test_stall_error_not_swallowed_by_partial_output(self, tmp_path, monkeypatch):
        target = tmp_path / "audio.wav"

        def fake_run(cmd, **kwargs):
            write_wav(Path(cmd[-1]), 2.0)
            raise AudioError("ffmpeg 超过 180 秒没有任何进展，已中止")

        monkeypatch.setattr(audio, "run_ffmpeg", fake_run)
        with pytest.raises(AudioError, match="没有任何进展"):
            audio.extract_audio("movie.mkv", str(target))
        assert not target.exists()
