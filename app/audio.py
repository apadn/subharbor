"""音频处理：ffmpeg 探测、抽取 16k 单声道 WAV、按固定时长切块。"""

from __future__ import annotations

import math
import os
import re
import subprocess
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import ffmpeg_bin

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
