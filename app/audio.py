"""音频处理：ffmpeg 探测、抽取 16k 单声道 WAV、按固定时长切块。"""

from __future__ import annotations

import math
import os
import re
import subprocess
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import ffmpeg_bin

DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")
AUDIO_STREAM_RE = re.compile(r"Stream #\d+:\d+[^\n]*?:\s*Audio:", re.I)
VIDEO_STREAM_RE = re.compile(r"Stream #\d+:\d+[^\n]*?:\s*Video:", re.I)


class AudioError(Exception):
    """ffmpeg 处理失败。"""


class AudioAborted(AudioError):
    """处理被取消或服务停止中断。aborted_reason 为 cancel / stop。"""

    def __init__(self, reason: str):
        super().__init__(f"ffmpeg 已中止：{reason}")
        self.reason = reason


@dataclass
class MediaInfo:
    duration: float
    has_audio: bool
    has_video: bool
    audio_streams: int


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
    return MediaInfo(duration=duration, has_audio=audio_streams > 0, has_video=has_video, audio_streams=audio_streams)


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


def run_ffmpeg(
    cmd: list[str],
    *,
    timeout: float,
    abort_check: Callable[[], str | None] | None = None,
) -> None:
    """运行 ffmpeg 并支持协作式中止。abort_check 返回 'cancel' / 'stop' / None。"""
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=_flags(),
        )
    except FileNotFoundError as exc:
        raise AudioError("未找到 ffmpeg，请确认镜像内已安装或在 SUBHARBOR_FFMPEG_BIN 指定路径") from exc

    start = time.monotonic()
    try:
        while proc.poll() is None:
            if abort_check is not None:
                reason = abort_check()
                if reason:
                    proc.kill()
                    proc.communicate()
                    raise AudioAborted(reason)
            if time.monotonic() - start > timeout:
                proc.kill()
                proc.communicate()
                raise AudioError("ffmpeg 处理超时")
            time.sleep(0.2)
        _out, err = proc.communicate()
    except BaseException:
        if proc.poll() is None:
            proc.kill()
        raise
    if proc.returncode != 0:
        tail = _decode(err or b"").strip().splitlines()[-3:]
        raise AudioError("ffmpeg 处理失败：" + " | ".join(tail))


def extract_audio(
    video_path: str,
    wav_path: str,
    *,
    sample_rate: int = 16000,
    timeout: float = 3600,
    abort_check: Callable[[], str | None] | None = None,
) -> str:
    """抽取第一条音轨为 16k 单声道 16bit WAV。先写临时文件再原子替换。"""
    target = Path(wav_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.stem + ".partial.wav")
    cmd = [
        ffmpeg_bin(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video_path),
        "-vn", "-sn", "-dn",
        "-ac", "1", "-ar", str(sample_rate), "-c:a", "pcm_s16le",
        "-f", "wav", str(tmp),
    ]
    try:
        if tmp.exists():
            tmp.unlink()
        run_ffmpeg(cmd, timeout=timeout, abort_check=abort_check)
        if not tmp.exists() or tmp.stat().st_size <= 44:
            raise AudioError("音频抽取结果为空，视频可能没有可用音轨")
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return str(target)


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
