"""音频处理：ffmpeg 探测、抽取 16k 单声道 WAV、按固定时长切块。"""

from __future__ import annotations

import logging
import math
import os
import re
import subprocess
import tempfile
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import ffmpeg_bin

log = logging.getLogger("subharbor.audio")

DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")
AUDIO_STREAM_RE = re.compile(r"Stream #\d+:\d+[^\n]*?:\s*Audio:", re.I)
VIDEO_STREAM_RE = re.compile(r"Stream #\d+:\d+[^\n]*?:\s*Video:", re.I)
STREAM_LINE_RE = re.compile(
    r"^\s*Stream #\d+:(\d+)(?:\[[^\]]*\])?(?:\(([^)]*)\))?:\s*([A-Za-z]+):\s*(.+?)\s*$"
)
STREAM_TITLE_RE = re.compile(r"^\s*(?:title|LANGUAGE|language)\s*:\s*(.*?)\s*$")

# 文本类字幕编码，可抽样读取内容判断中文；图形字幕（PGS/VobSub）无法直接转文本
TEXT_SUBTITLE_CODECS = {
    "subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text", "microdvd",
    "subviewer", "subviewer1", "sami", "jacosub", "mpl2", "pjs", "realtext", "stl", "vplayer", "lrc",
}
CHINESE_LANG_CODES = {
    "zh", "zho", "chi", "chs", "cht", "cn", "sc", "tc", "cmn", "yue",
    "zh-cn", "zh-tw", "zh-hk", "zh-sg", "zh-hans", "zh-hant", "zh-hans-cn", "zh-hant-tw",
}
CHINESE_TITLE_RE = re.compile(
    r"中文|中字|简中|繁中|简体|繁体|简英|繁英|中英|双语|简体中文|繁体中文|"
    r"chs|cht|chi|zho|chinese|mandarin|cantonese",
    re.I,
)


class AudioError(Exception):
    """ffmpeg 处理失败。"""


class FfmpegProcessError(AudioError):
    """ffmpeg 以非零状态退出（输出可能只写了一部分）。"""


class AudioAborted(AudioError):
    """处理被取消或服务停止中断。aborted_reason 为 cancel / stop。"""

    def __init__(self, reason: str):
        super().__init__(f"ffmpeg 已中止：{reason}")
        self.reason = reason


@dataclass
class SubtitleTrack:
    """媒体容器内嵌的字幕轨道（index 为该轨道在全部字幕轨中的序号）。"""

    index: int
    codec: str
    language: str = ""
    title: str = ""


@dataclass
class MediaInfo:
    duration: float
    has_audio: bool
    has_video: bool
    audio_streams: int
    subtitle_streams: list[SubtitleTrack] = field(default_factory=list)


def _flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        creationflags=_flags(),
    )


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def parse_media_info(stderr_text: str) -> MediaInfo:
    """从 `ffmpeg -i` 的输出里解析时长与音视频轨。"""
    m = DURATION_RE.search(stderr_text)
    duration = 0.0
    if m:
        hours, minutes, seconds = int(m.group(1)), int(m.group(2)), float(m.group(3))
        duration = hours * 3600 + minutes * 60 + seconds
    audio_streams = len(AUDIO_STREAM_RE.findall(stderr_text))
    has_video = bool(VIDEO_STREAM_RE.search(stderr_text))
    return MediaInfo(
        duration=duration, has_audio=audio_streams > 0, has_video=has_video,
        audio_streams=audio_streams, subtitle_streams=parse_subtitle_streams(stderr_text),
    )


def parse_subtitle_streams(stderr_text: str) -> list[SubtitleTrack]:
    """从 `ffmpeg -i` 输出解析内嵌字幕轨道及其语言/标题元数据。"""
    tracks: list[SubtitleTrack] = []
    current: SubtitleTrack | None = None
    for line in stderr_text.splitlines():
        m = STREAM_LINE_RE.match(line)
        if m:
            current = None
            kind = m.group(3).lower()
            if kind == "subtitle":
                codec = m.group(4).split()[0].lower() if m.group(4).strip() else ""
                current = SubtitleTrack(
                    index=len(tracks), codec=codec, language=(m.group(2) or "").strip(),
                )
                tracks.append(current)
            continue
        if current is not None:
            t = STREAM_TITLE_RE.match(line)
            if t:
                keyword = line.strip().split(":", 1)[0].strip().lower()
                if keyword == "title":
                    current.title = t.group(1)
                elif keyword == "language" and not current.language:
                    current.language = t.group(1)
    return tracks


def subtitle_track_is_chinese(track: SubtitleTrack) -> bool:
    code = (track.language or "").strip().lower().replace("_", "-")
    if code in CHINESE_LANG_CODES or code.startswith("zh-"):
        return True
    return bool(track.title and CHINESE_TITLE_RE.search(track.title))


def _sample_subtitle_is_chinese(path: str, rel_index: int, *, timeout: float = 8.0) -> bool:
    """抽取文本字幕轨道前段做中文占比判定（用于未标注语言的轨道）。"""
    from .languages import decode_subtitle_bytes, text_is_chinese

    cmd = [
        ffmpeg_bin(), "-v", "error", "-nostdin", "-i", str(path),
        "-map", f"0:s:{rel_index}", "-f", "srt", "-",
    ]
    try:
        cp = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=timeout, creationflags=_flags(),
        )
    except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired):
        return False
    raw = (cp.stdout or b"")[:262144]
    if not raw:
        return False
    return text_is_chinese(decode_subtitle_bytes(raw))


def has_embedded_chinese_subtitle(path: str) -> bool:
    """判断视频容器是否内嵌中文字幕轨道。"""
    try:
        info = probe_media(path)
    except AudioError:
        return False
    tracks = info.subtitle_streams
    if not tracks:
        return False
    if any(subtitle_track_is_chinese(t) for t in tracks):
        return True
    for t in tracks:
        if t.codec in TEXT_SUBTITLE_CODECS and (not t.language or t.language.strip().lower() == "und"):
            if _sample_subtitle_is_chinese(path, t.index):
                return True
    return False


def probe_media(path: str) -> MediaInfo:
    """调用 ffmpeg 读取媒体信息（不依赖 ffprobe）。"""
    if not os.path.isfile(path):
        raise AudioError("源文件不存在")
    try:
        cp = _run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-i", str(path)], timeout=60)
    except FileNotFoundError as exc:
        raise AudioError("未找到 ffmpeg，请确认镜像内已安装或在 SUBHARBOR_FFMPEG_BIN 指定路径") from exc
    except subprocess.TimeoutExpired as exc:
        raise AudioError("ffmpeg 探测超时") from exc
    text = _decode(cp.stderr)
    info = parse_media_info(text)
    if info.duration <= 0 and "Invalid data found" in text:
        raise AudioError("无法解析媒体文件，文件可能已损坏")
    return info


def _tail_text(file_obj, limit: int = 8192) -> str:
    try:
        file_obj.flush()
        size = file_obj.seek(0, os.SEEK_END)
        file_obj.seek(max(0, size - limit))
        return _decode(file_obj.read())
    except OSError:
        return ""


def _read_new_output(file_obj, offset: int) -> tuple[bytes, int]:
    file_obj.flush()
    size = file_obj.seek(0, os.SEEK_END)
    if size <= offset:
        return b"", offset
    file_obj.seek(offset)
    return file_obj.read(size - offset), size


def _parse_progress_seconds(line: bytes) -> float | None:
    """解析 ffmpeg -progress 输出里的已处理时长。"""
    if line.startswith(b"out_time_us=") or line.startswith(b"out_time_ms="):
        try:
            return max(0.0, int(line.split(b"=", 1)[1].strip()) / 1_000_000.0)
        except ValueError:
            return None
    if line.startswith(b"out_time="):
        raw = line.split(b"=", 1)[1].strip().decode("ascii", "ignore")
        m = re.match(r"(\d+):(\d{2}):(\d{2}(?:\.\d+)?)", raw)
        if m:
            return max(0.0, int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)))
    return None


def run_ffmpeg(
    cmd: list[str],
    *,
    timeout: float,
    abort_check: Callable[[], str | None] | None = None,
    on_progress: Callable[[float], None] | None = None,
    total_duration: float = 0.0,
    stall_timeout: float = 0.0,
) -> None:
    """运行 ffmpeg 并支持协作式中止、进度回报与无进展检测。

    输出重定向到临时文件而不是管道：损坏片源可能刷出大量错误日志，管道写满后
    ffmpeg 会阻塞在写入上，父进程却一直等它退出，形成死锁。读写分别打开独立
    的文件句柄，避免父子进程共享文件偏移互相干扰。stall_timeout 在子进程持续
    没有产生任何进度输出时中止它。
    """
    out_path = err_path = ""
    handles: list = []
    try:
        try:
            fd, out_path = tempfile.mkstemp(prefix="subharbor-ffmpeg-out-")
            os.close(fd)
            fd, err_path = tempfile.mkstemp(prefix="subharbor-ffmpeg-err-")
            os.close(fd)
            out_w = open(out_path, "wb")
            err_w = open(err_path, "wb")
            out_r = open(out_path, "rb")
            err_r = open(err_path, "rb")
            handles = [out_w, err_w, out_r, err_r]
        except OSError as exc:
            raise AudioError(f"无法创建临时文件：{exc}") from exc
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=out_w,
                stderr=err_w,
                creationflags=_flags(),
            )
        except FileNotFoundError as exc:
            raise AudioError("未找到 ffmpeg，请确认镜像内已安装或在 SUBHARBOR_FFMPEG_BIN 指定路径") from exc

        start = time.monotonic()
        last_activity = start
        last_report = start
        out_pos = 0
        pending = b""
        last_frac = -1.0
        try:
            while proc.poll() is None:
                if abort_check is not None:
                    reason = abort_check()
                    if reason:
                        proc.kill()
                        proc.wait()
                        raise AudioAborted(reason)
                now = time.monotonic()
                if now - start > timeout:
                    proc.kill()
                    proc.wait()
                    raise AudioError("ffmpeg 处理超时")
                if on_progress is not None or stall_timeout > 0:
                    chunk, out_pos = _read_new_output(out_r, out_pos)
                    if chunk:
                        pending += chunk
                        *lines, pending = pending.split(b"\n")
                        if pending:
                            last_activity = now
                        for line in lines:
                            line = line.strip()
                            if not line:
                                continue
                            last_activity = now
                            if line == b"progress=end":
                                if on_progress is not None and last_frac < 1.0:
                                    last_frac = 1.0
                                    last_report = now
                                    on_progress(1.0)
                                continue
                            if on_progress is None or total_duration <= 0:
                                continue
                            seconds = _parse_progress_seconds(line)
                            if seconds is None:
                                continue
                            frac = min(1.0, max(0.0, seconds / total_duration))
                            if (last_frac < 0 or now - last_report >= 1.0) and abs(frac - last_frac) >= 0.001:
                                last_report = now
                                last_frac = frac
                                on_progress(frac)
                    if stall_timeout > 0 and now - last_activity > stall_timeout:
                        proc.kill()
                        proc.wait()
                        raise AudioError(f"ffmpeg 超过 {int(stall_timeout)} 秒没有任何进展，已中止")
                time.sleep(0.2)
            proc.wait()
        except BaseException:
            if proc.poll() is None:
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            raise
        if proc.returncode != 0:
            tail = _tail_text(err_r).strip().splitlines()[-3:]
            raise FfmpegProcessError("ffmpeg 处理失败：" + " | ".join(tail))
    finally:
        for handle in handles:
            try:
                handle.close()
            except OSError:
                pass
        for path in (out_path, err_path):
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass


def extract_audio(
    video_path: str,
    wav_path: str,
    *,
    sample_rate: int = 16000,
    timeout: float = 3600,
    abort_check: Callable[[], str | None] | None = None,
    on_progress: Callable[[float], None] | None = None,
    total_duration: float = 0.0,
    stall_timeout: float = 180.0,
) -> str:
    """抽取第一条音轨为 16k 单声道 16bit WAV。先写临时文件再原子替换。

    片源音轨有局部损坏时 ffmpeg 可能解码出错后非零退出，只要已写出可用的
    音频就保留已完成的部分继续后续流程，而不是让整个任务失败。
    """
    target = Path(wav_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.stem + ".partial.wav")
    cmd = [
        ffmpeg_bin(), "-nostdin", "-hide_banner", "-loglevel", "error", "-nostats", "-y",
        "-progress", "pipe:1",
        "-fflags", "+discardcorrupt", "-err_detect", "ignore_err",
        "-i", str(video_path),
        "-vn", "-sn", "-dn",
        # 音轨时间戳出现空洞或坏帧被丢弃时补静音，保证 WAV 时间轴与视频画面一致
        "-af", "aresample=async=1:first_pts=0",
        "-ac", "1", "-ar", str(sample_rate), "-c:a", "pcm_s16le",
        "-f", "wav", str(tmp),
    ]
    try:
        if tmp.exists():
            tmp.unlink()
        try:
            run_ffmpeg(
                cmd, timeout=timeout, abort_check=abort_check,
                on_progress=on_progress, total_duration=total_duration,
                stall_timeout=stall_timeout,
            )
        except FfmpegProcessError as exc:
            if not _has_usable_wav(tmp):
                raise
            log.warning("音频抽取过程中出现解码错误，已保留部分音频：%s（%s）", video_path, exc)
        if not _has_usable_wav(tmp):
            raise AudioError("音频抽取结果为空，视频可能没有可用音轨")
        if total_duration > 0:
            try:
                _c, rate, frames = wav_info(str(tmp))
                extracted = frames / rate if rate > 0 else 0.0
            except (OSError, wave.Error, EOFError):
                extracted = 0.0
            if extracted > 0 and extracted < total_duration - 3:
                log.warning(
                    "音频抽取结果短于视频时长（%.1fs / %.1fs），后半段可能因片源损坏无法解码：%s",
                    extracted, total_duration, video_path,
                )
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return str(target)


def _has_usable_wav(path: Path) -> bool:
    try:
        if not path.exists() or path.stat().st_size <= 44 + 16000 * 2:
            return False
        channels, rate, frames = wav_info(str(path))
    except (OSError, wave.Error, EOFError):
        return False
    return channels == 1 and rate > 0 and frames > 0


def format_duration(seconds: float) -> str:
    """把秒数格式化为 12:34 或 1:23:45。"""
    total = int(round(max(0.0, float(seconds))))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def wav_info(wav_path: str) -> tuple[int, int, int]:
    """返回 (声道数, 采样率, 采样帧数)。"""
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnchannels(), wf.getframerate(), wf.getnframes()


def wav_duration(wav_path: str) -> float:
    channels, rate, frames = wav_info(wav_path)
    if rate <= 0:
        return 0.0
    return frames / float(rate)


def split_wav(wav_path: str, out_dir: str, chunk_seconds: int) -> list[str]:
    """把 WAV 按秒切成等长分块，已存在且完整的块直接复用（断点续传基础）。"""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    channels, rate, total_frames = wav_info(wav_path)
    if rate <= 0 or total_frames <= 0:
        raise AudioError("WAV 文件为空")
    frames_per_chunk = int(rate) * int(chunk_seconds)
    count = max(1, math.ceil(total_frames / frames_per_chunk))
    files: list[str] = []

    with wave.open(str(wav_path), "rb") as src:
        for idx in range(count):
            dest = out_path / f"chunk_{idx:04d}.wav"
            files.append(str(dest))
            expected_frames = min(frames_per_chunk, total_frames - idx * frames_per_chunk)
            if expected_frames <= 0:
                continue
            if dest.exists():
                try:
                    _c, r, n = wav_info(str(dest))
                    if r == rate and n == expected_frames:
                        # 跳过前先移动读指针
                        src.setpos(idx * frames_per_chunk)
                        continue
                except (wave.Error, EOFError, OSError):
                    pass
            src.setpos(idx * frames_per_chunk)
            frames = src.readframes(expected_frames)
            tmp = dest.with_name(dest.name + ".tmp")
            try:
                with wave.open(str(tmp), "wb") as dst:
                    dst.setnchannels(channels)
                    dst.setsampwidth(src.getsampwidth())
                    dst.setframerate(rate)
                    dst.writeframes(frames)
                os.replace(tmp, dest)
            finally:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
    return files
