"""Whisper 适配层、引擎接口与设置接口测试。"""

from __future__ import annotations

import sys
import types
import wave
from types import SimpleNamespace

import pytest

import app.main as main_mod
from app.config import resolved_model_dir
from app.engines import whisper as whisper_mod
from app.engines.whisper import (
    WhisperConfig,
    WhisperEngine,
    clear_model_cache,
    is_model_present,
    prepare_whisper,
    resolve_local_model,
    whisper_status,
)


class FakeWhisperModel:
    instances: list["FakeWhisperModel"] = []
    init_kwargs: list[dict] = []
    transcribe_kwargs: list[dict] = []
    detect_language_calls: list = []
    detect_language_result: tuple = ("ja", 0.98)
    detect_language_error: Exception | None = None
    fail_with: Exception | None = None
    segments: list[SimpleNamespace] = []
    info: SimpleNamespace = SimpleNamespace(duration=100.0, language="en", language_probability=0.98)

    def __init__(self, model_size_or_path, device="auto", device_index=0, compute_type="default",
                 cpu_threads=0, num_workers=1, download_root=None, local_files_only=False, **kwargs):
        if FakeWhisperModel.fail_with is not None:
            raise FakeWhisperModel.fail_with
        FakeWhisperModel.instances.append(self)
        FakeWhisperModel.init_kwargs.append({
            "model": model_size_or_path, "device": device, "compute_type": compute_type,
            "cpu_threads": cpu_threads, "download_root": download_root,
            "local_files_only": local_files_only,
        })

    def transcribe(self, audio, **kwargs):
        FakeWhisperModel.transcribe_kwargs.append({"audio": audio, **kwargs})
        return iter(list(FakeWhisperModel.segments)), FakeWhisperModel.info

    def detect_language(self, audio=None, **kwargs):
        FakeWhisperModel.detect_language_calls.append(audio)
        if FakeWhisperModel.detect_language_error is not None:
            raise FakeWhisperModel.detect_language_error
        return (*FakeWhisperModel.detect_language_result, [])


@pytest.fixture
def fake_whisper(monkeypatch):
    FakeWhisperModel.instances = []
    FakeWhisperModel.init_kwargs = []
    FakeWhisperModel.transcribe_kwargs = []
    FakeWhisperModel.detect_language_calls = []
    FakeWhisperModel.detect_language_result = ("ja", 0.98)
    FakeWhisperModel.detect_language_error = None
    FakeWhisperModel.fail_with = None
    FakeWhisperModel.info = SimpleNamespace(duration=100.0, language="ja", language_probability=0.98)
    FakeWhisperModel.segments = [
        SimpleNamespace(start=0.0, end=12.5, text=" こんにちは "),
        SimpleNamespace(start=12.5, end=13.0, text="   "),
        SimpleNamespace(start=13.0, end=25.0, text="世界"),
    ]
    module = types.ModuleType("faster_whisper")
    module.WhisperModel = FakeWhisperModel
    module.__version__ = "1.2.1"
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    clear_model_cache()
    yield FakeWhisperModel
    clear_model_cache()


def make_cfg(tmp_path, **overrides) -> WhisperConfig:
    base = dict(
        model="small", device="cpu", compute_type="int8", cpu_threads=3, beam_size=1,
        vad=True, language="auto", initial_prompt="", download_root=str(tmp_path / "models"),
        local_only=False,
    )
    base.update(overrides)
    return WhisperConfig(**base)


def test_adapter_passes_cpu_int8_options_and_collects_segments(tmp_path, fake_whisper):
    cfg = make_cfg(tmp_path, language="ja", initial_prompt="请使用简体中文标点", beam_size=2)
    engine = WhisperEngine(cfg)
    progress: list[float] = []
    result = engine.transcribe("chunk.wav", on_progress=lambda f, t: progress.append(f))

    assert fake_whisper.init_kwargs == [{
        "model": "small", "device": "cpu", "compute_type": "int8", "cpu_threads": 3,
        "download_root": str(tmp_path / "models"), "local_files_only": False,
    }]
    call = fake_whisper.transcribe_kwargs[0]
    assert call["audio"] == "chunk.wav"
    assert call["language"] == "ja"
    assert call["beam_size"] == 2
    assert call["vad_filter"] is True
    assert call["condition_on_previous_text"] is False
    assert call["temperature"] == 0.0
    assert call["initial_prompt"] == "请使用简体中文标点"
    assert call["vad_parameters"] == {"min_silence_duration_ms": 500}

    assert [(s.start, s.end, s.text) for s in result.segments] == [(0.0, 12.5, "こんにちは"), (13.0, 25.0, "世界")]
    assert result.language == "ja"
    assert result.language_probability == pytest.approx(0.98)
    assert progress and progress[-1] == 1.0


def test_adapter_auto_language_and_vad_disabled(tmp_path, fake_whisper):
    engine = WhisperEngine(make_cfg(tmp_path, language="auto", vad=False))
    engine.transcribe("a.wav")
    call = fake_whisper.transcribe_kwargs[0]
    assert call["language"] is None
    assert call["vad_filter"] is False
    assert "vad_parameters" not in call
    assert "initial_prompt" not in call
    assert engine.name == "faster-whisper:small:int8"


def test_model_is_cached_per_config_and_unloaded(tmp_path, fake_whisper):
    cfg = make_cfg(tmp_path)
    first = WhisperEngine(cfg)
    first.transcribe("a.wav")
    second = WhisperEngine(make_cfg(tmp_path))
    second.transcribe("b.wav")
    assert len(fake_whisper.instances) == 1
    assert len(fake_whisper.transcribe_kwargs) == 2

    other = WhisperEngine(make_cfg(tmp_path, cpu_threads=4))
    other.transcribe("c.wav")
    assert len(fake_whisper.instances) == 2

    assert clear_model_cache() == 2
    assert clear_model_cache() == 0


def test_local_only_missing_model_fails_before_loading(tmp_path, fake_whisper):
    engine = WhisperEngine(make_cfg(tmp_path, local_only=True, language="auto"))
    with pytest.raises(RuntimeError, match="本地模式"):
        engine.transcribe("a.wav")
    assert fake_whisper.instances == []


def test_abort_check_interrupts_transcribe(tmp_path, fake_whisper):
    class Abort(Exception):
        pass

    def boom():
        raise Abort()

    engine = WhisperEngine(make_cfg(tmp_path))
    with pytest.raises(Abort):
        engine.transcribe("a.wav", abort_check=boom)


def test_model_presence_detection(tmp_path):
    cfg = make_cfg(tmp_path, model="small")
    assert is_model_present(cfg) is False
    snap = tmp_path / "models" / "models--Systran--faster-whisper-small" / "snapshots" / "abc123"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text("{}", encoding="utf-8")
    assert is_model_present(cfg) is False
    (snap / "model.bin").write_bytes(b"x")
    assert is_model_present(cfg) is True

    local = tmp_path / "my-model"
    (local / "snapshot").mkdir(parents=True)
    (local / "snapshot" / "model.bin").write_bytes(b"x")
    assert is_model_present(make_cfg(tmp_path, model=str(local))) is True
    assert resolve_local_model(make_cfg(tmp_path, model=str(local))) == local / "snapshot"
    assert is_model_present(make_cfg(tmp_path, model=str(tmp_path / "nope"))) is False


def test_manual_model_dir_under_download_root_is_detected(tmp_path):
    cfg = make_cfg(tmp_path, model="small")
    root = tmp_path / "models"
    manual = root / "faster-whisper-small"
    manual.mkdir(parents=True)
    assert is_model_present(cfg) is False
    (manual / "config.json").write_text("{}", encoding="utf-8")
    assert is_model_present(cfg) is False
    (manual / "model.bin").write_bytes(b"x")
    assert is_model_present(cfg) is True
    assert resolve_local_model(cfg) == manual
    # 默认模型目录下直接以模型名命名的目录也识别
    assert is_model_present(make_cfg(tmp_path, model="base")) is False
    (root / "base").mkdir()
    (root / "base" / "model.bin").write_bytes(b"x")
    assert resolve_local_model(make_cfg(tmp_path, model="base")) == root / "base"
    # 完整仓库名同样落到 faster-whisper-<模型名> 目录
    assert resolve_local_model(make_cfg(tmp_path, model="Systran/faster-whisper-small")) == manual


def test_whisper_yue_falls_back_to_zh_for_old_model(tmp_path, fake_whisper):
    from app.engines.base import TranscribeResult
    cfg = make_cfg(tmp_path, language="yue", vad=False)
    engine = WhisperEngine(cfg)
    result = engine.transcribe("chunk.wav")
    assert fake_whisper.transcribe_kwargs[0]["language"] == "zh"
    assert result.language == "yue"


def test_engine_loads_resolved_manual_dir(tmp_path, fake_whisper):
    cfg = make_cfg(tmp_path, model="small")
    manual = tmp_path / "models" / "faster-whisper-small"
    manual.mkdir(parents=True)
    (manual / "model.bin").write_bytes(b"x")
    WhisperEngine(cfg).ensure_loaded()
    assert FakeWhisperModel.init_kwargs[-1]["model"] == str(manual)


def test_status_detail_explains_missing_model(tmp_path):
    from app.config import Settings

    data_dir = tmp_path / "data"
    settings = Settings(whisper_model="small", whisper_model_dir=str(tmp_path / "models"))
    status = whisper_status(settings, str(data_dir))
    assert status["present"] is False
    assert "已查找" in status["detail"] and "faster-whisper-small" in status["detail"]
    # 目录存在但缺少 model.bin
    (tmp_path / "models" / "faster-whisper-small").mkdir(parents=True)
    status = whisper_status(settings, str(data_dir))
    assert status["present"] is False
    assert "缺少可读的 model.bin" in status["detail"]
    # 放入 model.bin 后转为就绪
    (tmp_path / "models" / "faster-whisper-small" / "model.bin").write_bytes(b"x")
    status = whisper_status(settings, str(data_dir))
    assert status["present"] is True
    assert status["detail"] == ""
    assert status["model_path"] == str(tmp_path / "models" / "faster-whisper-small")


def test_prepare_status_and_unload(tmp_path, fake_whisper):
    from app.config import Settings

    data_dir = tmp_path / "data"
    settings = Settings(
        whisper_model="small", whisper_compute_type="int8", whisper_cpu_threads=4,
        whisper_model_dir=str(tmp_path / "models"),
    )
    status = whisper_status(settings, str(data_dir))
    assert status["present"] is False
    assert status["loaded"] is False
    assert status["model_dir"] == str(tmp_path / "models")
    assert status["approx_download_mb"] == 460

    result = prepare_whisper(settings, str(data_dir))
    assert result["ok"] is True
    assert result["loaded"] is True
    assert result["elapsed_seconds"] >= 0
    status = whisper_status(settings, str(data_dir))
    assert status["loaded"] is True

    clear_model_cache()
    assert whisper_status(settings, str(data_dir))["loaded"] is False

    fake_whisper.fail_with = RuntimeError("下载失败：网络不可用")
    failed = prepare_whisper(settings, str(data_dir))
    assert failed["ok"] is False
    assert failed["loaded"] is False
    assert "网络不可用" in failed["error"]


def test_whisper_model_dir_follows_data_dir(tmp_path):
    from app.config import Settings

    settings = Settings()
    assert resolved_model_dir(settings, str(tmp_path)) == str(tmp_path / "models" / "whisper")
    settings = Settings(whisper_model_dir=str(tmp_path / "custom"))
    assert resolved_model_dir(settings, str(tmp_path)) == str(tmp_path / "custom")


# --------------------------------------------------------------------------- API


def test_settings_api_get_put_and_validation(client, env):
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    payload = resp.json()
    assert "settings" in payload and "env_locked" in payload
    assert payload["settings"]["chunk_seconds"] == 60

    resp = client.put("/api/settings", json={"chunk_seconds": 300, "whisper_model": "base"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["settings"]["chunk_seconds"] == 300
    assert body["settings"]["whisper_model"] == "base"
    assert env.ctx.settings.load().whisper_model == "base"

    bad = client.put("/api/settings", json={"chunk_seconds": 5})
    assert bad.status_code == 422
    assert "chunk_seconds" in bad.json()["detail"]
    bad_url = client.put("/api/settings", json={"translator_base_url": "not-a-url"})
    assert bad_url.status_code == 422
    assert env.ctx.settings.load().chunk_seconds == 300


def test_engines_status_api(client, env):
    env.ctx.settings.save({
        "translator_backend": "ollama", "translator_base_url": "http://127.0.0.1:9",
        "translator_timeout_seconds": 10,
    })
    resp = client.get("/api/engines/status", params={"refresh": "true"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"whisper", "translator"}
    assert body["whisper"]["model"] == "small"
    assert body["whisper"]["loaded"] is False
    assert body["translator"]["ok"] is False
    assert body["translator"]["backend"] == "ollama"

    # 缓存命中：第二次请求不刷新也应返回同样结构
    again = client.get("/api/engines/status").json()
    assert again["translator"]["ok"] is False


def test_translator_test_api(client, env):
    env.ctx.settings.save({"translator_backend": "none"})
    resp = client.post("/api/engines/translator/test", json={"text": "Hello world"})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "translation": "Hello world", "detail": "当前未启用翻译，返回原文"}

    empty = client.post("/api/engines/translator/test", json={"text": "   "})
    assert empty.status_code == 422

    env.ctx.settings.save({
        "translator_backend": "ollama", "translator_base_url": "http://127.0.0.1:9",
        "translator_timeout_seconds": 10,
    })
    failed = client.post("/api/engines/translator/test", json={"text": "Hello"})
    assert failed.status_code == 200
    data = failed.json()
    assert data["ok"] is False
    assert data["error"]


def test_whisper_prepare_and_unload_api(client, env, monkeypatch):
    calls = []

    def fake_prepare(settings, data_dir):
        calls.append((settings.whisper_model, data_dir))
        return {"ok": True, "present": True, "loaded": True, "model": settings.whisper_model,
                "model_dir": "x", "elapsed_seconds": 0.1}

    monkeypatch.setattr(main_mod, "prepare_whisper", fake_prepare)
    resp = client.post("/api/engines/whisper/prepare")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert calls and calls[0][0] == "small"

    events = client.get("/api/dashboard").json()["events"]
    assert any("Whisper 模型 small 已就绪" in e["message"] for e in events)

    monkeypatch.setattr(main_mod, "prepare_whisper", lambda s, d: {"ok": False, "error": "磁盘已满"})
    failed = client.post("/api/engines/whisper/prepare")
    assert failed.status_code == 200
    assert failed.json()["ok"] is False
    events = client.get("/api/dashboard").json()["events"]
    assert any("磁盘已满" in e["message"] for e in events)

    unload = client.post("/api/engines/whisper/unload")
    assert unload.status_code == 200
    assert unload.json() == {"ok": True, "unloaded": 0}


def test_scan_and_scans_api(client, env):
    video = env.media / "movies" / "demo.mkv"
    video.write_bytes(b"x" * 2048)
    resp = client.post("/api/scan")
    assert resp.status_code == 200, resp.text
    summary = resp.json()
    assert summary["ok"] is True
    assert summary["videos_found"] == 1
    assert summary["queued"] == 1

    scans = client.get("/api/scans").json()
    assert scans["last"]["id"] == summary["run_id"]
    assert len(scans["items"]) >= 1

    outside = client.post("/api/scan", json={"root": str(env.data_dir)})
    assert outside.status_code == 200
    assert outside.json()["ok"] is False


def test_static_frontend_served(client):
    index = client.get("/")
    assert index.status_code == 200
    assert "SubHarbor" in index.text
    css = client.get("/static/app.css")
    assert css.status_code == 200
    assert "--accent" in css.text or "prefers-color-scheme" in css.text
    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "renderView" in js.text


def test_requirements_pin_av_below_19():
    from pathlib import Path

    lines = [
        line.strip().replace(" ", "")
        for line in (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(encoding="utf-8").splitlines()
    ]
    assert "faster-whisper==1.2.1" in lines
    # faster-whisper 1.2.1 会传 metadata_errors，PyAV 19 已移除该参数
    assert any(line.startswith("av") and "<19" in line for line in lines)


# --------------------------------------------------------------------------- VAD 分组转写
def _write_wav(path, seconds: float, amplitude: float = 0.01, rate: int = 16000) -> None:
    import numpy as np

    samples = (np.full(int(seconds * rate), amplitude, dtype=np.float32) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples.tobytes())


class FakeSpeechTimestampsMap:
    def __init__(self, chunks, sampling_rate, time_precision=2):
        self.base = chunks[0]["start"] / sampling_rate

    def get_original_time(self, time, chunk_index=None, is_end=False):
        return round(self.base + time, 2)


def install_fake_vad(monkeypatch, chunks, seen):
    module = types.ModuleType("faster_whisper.vad")

    class VadOptions:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def get_speech_timestamps(audio, options=None):
        seen.append({"audio": audio, "kwargs": getattr(options, "kwargs", {})})
        return [dict(c) for c in chunks]

    module.VadOptions = VadOptions
    module.SpeechTimestampsMap = FakeSpeechTimestampsMap
    module.get_speech_timestamps = get_speech_timestamps
    monkeypatch.setitem(sys.modules, "faster_whisper.vad", module)
    return module


def test_vad_path_normalizes_groups_and_maps_timestamps(tmp_path, fake_whisper, monkeypatch):
    wav = tmp_path / "chunk.wav"
    _write_wav(wav, 8.0, amplitude=0.01)
    seen: list[dict] = []
    install_fake_vad(monkeypatch, [
        {"start": 0, "end": 16000 * 2},
        {"start": 16000 * 5, "end": 16000 * 7},
    ], seen)

    engine = WhisperEngine(make_cfg(tmp_path))
    progress: list[float] = []
    result = engine.transcribe(str(wav), on_progress=lambda f, t: progress.append(f))

    # VAD 输入经过分块自动增益，振幅被放大
    assert seen and float(abs(seen[0]["audio"]).max()) > 0.05
    assert seen[0]["kwargs"]["threshold"] == whisper_mod._VAD_THRESHOLD

    # 间隔 3 秒超过上限，拆成两组分别识别；先用语音样本整体检测语言，再固定给所有组
    assert len(fake_whisper.detect_language_calls) == 1
    assert len(fake_whisper.detect_language_calls[0]) == 16000 * 4
    assert len(fake_whisper.transcribe_kwargs) == 2
    first, second = fake_whisper.transcribe_kwargs
    assert not isinstance(first["audio"], str)
    assert len(first["audio"]) == 16000 * 2
    assert len(second["audio"]) == 16000 * 2
    assert first["vad_filter"] is False and second["vad_filter"] is False
    assert first["language"] == "ja" and second["language"] == "ja"

    assert [(s.start, s.end, s.text) for s in result.segments] == [
        (0.0, 12.5, "こんにちは"), (13.0, 25.0, "世界"),
        (5.0, 17.5, "こんにちは"), (18.0, 30.0, "世界"),
    ]
    assert result.language == "ja"
    assert result.language_probability == pytest.approx(0.98)
    assert progress and progress[-1] == 1.0


def test_vad_path_language_detection_falls_back_to_first_group(tmp_path, fake_whisper, monkeypatch):
    wav = tmp_path / "chunk.wav"
    _write_wav(wav, 8.0, amplitude=0.01)
    install_fake_vad(monkeypatch, [
        {"start": 0, "end": 16000 * 2},
        {"start": 16000 * 5, "end": 16000 * 7},
    ], [])
    fake_whisper.detect_language_error = RuntimeError("detect failed")

    engine = WhisperEngine(make_cfg(tmp_path))
    result = engine.transcribe(str(wav))

    first, second = fake_whisper.transcribe_kwargs
    assert first["language"] is None and second["language"] == "ja"
    assert result.language == "ja"
    assert result.language_probability == pytest.approx(0.98)


def test_vad_path_uses_detected_language_for_all_groups(tmp_path, fake_whisper, monkeypatch):
    wav = tmp_path / "chunk.wav"
    _write_wav(wav, 8.0, amplitude=0.01)
    install_fake_vad(monkeypatch, [
        {"start": 0, "end": 16000 * 2},
        {"start": 16000 * 5, "end": 16000 * 7},
    ], [])
    fake_whisper.detect_language_result = ("zh", 0.93)

    engine = WhisperEngine(make_cfg(tmp_path))
    result = engine.transcribe(str(wav))

    assert [call["language"] for call in fake_whisper.transcribe_kwargs] == ["zh", "zh"]
    assert result.language == "zh"
    assert result.language_probability == pytest.approx(0.93)


def test_vad_path_without_speech_returns_empty(tmp_path, fake_whisper, monkeypatch):
    wav = tmp_path / "chunk.wav"
    _write_wav(wav, 3.0, amplitude=0.05)
    seen: list[dict] = []
    install_fake_vad(monkeypatch, [], seen)

    engine = WhisperEngine(make_cfg(tmp_path, language="zh"))
    progress: list[float] = []
    result = engine.transcribe(str(wav), on_progress=lambda f, t: progress.append(f))

    assert fake_whisper.transcribe_kwargs == []
    assert result.segments == []
    assert result.language == "zh"
    assert progress == [1.0]


def test_vad_chunks_grouping_limits():
    chunks = [
        {"start": 0, "end": 16000 * 20},
        {"start": 16000 * 21, "end": 16000 * 25},
        {"start": 16000 * 26, "end": 16000 * 30},
        {"start": 16000 * 40, "end": 16000 * 41},
    ]
    groups = whisper_mod._split_speech_groups(
        chunks, max_group_samples=16000 * 27, max_gap_samples=int(16000 * 2.5),
    )
    assert [[c["start"] for c in group] for group in groups] == [[0, 16000 * 21], [16000 * 26], [16000 * 40]]


def test_normalize_levels_boosts_quiet_audio_and_limits_peak():
    import numpy as np

    quiet = np.full(16000 * 12, 0.02, dtype=np.float32)
    boosted = whisper_mod._normalize_levels(quiet)
    assert float(np.abs(boosted).max()) == pytest.approx(0.1, rel=1e-3)
    assert float(np.abs(boosted).max()) <= 0.99 + 1e-6

    loud = np.full(16000 * 3, 0.8, dtype=np.float32)
    attenuated = whisper_mod._normalize_levels(loud)
    assert float(np.abs(attenuated).max()) <= 0.99 + 1e-6


def test_load_wav_rejects_non_16k_mono(tmp_path):
    stereo = tmp_path / "stereo.wav"
    with wave.open(str(stereo), "wb") as writer:
        writer.setnchannels(2)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(b"\x00\x00" * 4)
    assert whisper_mod._load_wav_pcm16(stereo) is None
    assert whisper_mod._load_wav_pcm16(tmp_path / "missing.wav") is None
