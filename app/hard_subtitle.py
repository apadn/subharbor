"""硬字幕识别：抽帧 + OCR 判断画面是否已烧录中文字幕。"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from typing import Any, Sequence

from .config import ffmpeg_bin

log = logging.getLogger("subharbor.hardsub")

HAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
KANA_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")

SAMPLE_COUNT = 8
OCR_SCORE_MIN = 0.5
FRAME_WIDTH = 1280
FRAME_TIMEOUT = 12.0
# 画面下部约 34% 区域，覆盖常见字幕位置
CROP_FILTER = f"crop=iw:2*trunc(ih*0.17):0:2*trunc(ih*0.33),scale={FRAME_WIDTH}:-2"

_engine: Any = None
_engine_lock = threading.Lock()
_engine_failed = False
_engine_error_logged = False
_ocr_lock = threading.Lock()


def ocr_available() -> bool:
    try:
        import rapidocr  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def sample_timestamps(duration: float) -> list[float]:
    """在避开片头片尾的区间内均匀取帧时间点。"""
    if duration <= 0:
        return []
    if duration >= 120:
        count, lo, hi = SAMPLE_COUNT, 0.08, 0.88
    elif duration >= 20:
        count, lo, hi = 5, 0.05, 0.90
    else:
        count, lo, hi = 3, 0.05, 0.85
    start, end = duration * lo, duration * hi
    if count <= 1 or end <= start:
        return [round(max(0.0, start), 3)]
    return [round(max(0.0, start + (end - start) * i / (count - 1)), 3) for i in range(count)]


def frame_text_stats(texts: Sequence[str]) -> tuple[int, int]:
    """返回 (汉字数, 假名数)。"""
    joined = "".join(str(t) for t in texts)
    return len(HAN_RE.findall(joined)), len(KANA_RE.findall(joined))


def cached_probe_result(value: str, fingerprint: str) -> bool | None:
    """解析 media.hard_probe 缓存值；不匹配当前文件指纹返回 None。"""
    prefix = f"{fingerprint}|"
    if not fingerprint or not value.startswith(prefix):
        return None
    result = value[len(prefix):]
    if result == "zh":
        return True
    if result == "no":
        return False
    return None


def looks_like_chinese_subtitles(frames: Sequence[Sequence[str]]) -> bool:
    """多帧 OCR 文本判定是否存在中文字幕（排除日文假名台词）。"""
    if not frames:
        return False
    zh_frames = kana_frames = total_han = total_kana = 0
    for texts in frames:
        han, kana = frame_text_stats(texts)
        total_han += han
        total_kana += kana
        if han >= 2 and kana == 0:
            zh_frames += 1
        if kana >= 1:
            kana_frames += 1
    needed = 2 if len(frames) >= 5 else 1
    if zh_frames < needed:
        return False
    if kana_frames > 1:
        return False
    if total_kana > max(3, int(total_han * 0.10)):
        return False
    return True


def _flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _get_engine():
    global _engine, _engine_failed, _engine_error_logged
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is not None:
            return _engine
        if _engine_failed:
            return None
        try:
            from rapidocr import RapidOCR

            threads = max(1, min(2, os.cpu_count() or 1))
            _engine = RapidOCR(params={
                "Global.log_level": "error",
                "EngineConfig.onnxruntime.intra_op_num_threads": threads,
            })
        except Exception as exc:  # noqa: BLE001
            _engine_failed = True
            if not _engine_error_logged:
                _engine_error_logged = True
                log.warning("硬字幕 OCR 引擎初始化失败：%s: %s", type(exc).__name__, exc)
            return None
        return _engine


def _reset_engine() -> None:
    """测试辅助：清空延迟加载的 OCR 引擎。"""
    global _engine, _engine_failed, _engine_error_logged
    with _engine_lock:
        _engine = None
        _engine_failed = False
        _engine_error_logged = False


def _extract_crop(video: str, ts: float, timeout: float = FRAME_TIMEOUT) -> bytes | None:
    cmd = [
        ffmpeg_bin(), "-nostdin", "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, ts):.3f}", "-i", str(video),
        "-frames:v", "1", "-an", "-sn", "-dn",
        "-vf", CROP_FILTER,
        "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "3", "-",
    ]
    try:
        cp = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=timeout, creationflags=_flags(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if cp.returncode != 0 or not cp.stdout:
        return None
    return cp.stdout


def _ocr_image(data: bytes) -> list[str] | None:
    with _ocr_lock:
        engine = _get_engine()
        if engine is None:
            return None
        try:
            result = engine(data)
            texts = getattr(result, "txts", None) or ()
            scores = getattr(result, "scores", None) or ()
            out: list[str] = []
            for text, score in zip(texts, scores):
                try:
                    ok = score is None or float(score) >= OCR_SCORE_MIN
                except (TypeError, ValueError):
                    ok = False
                if ok and text:
                    out.append(str(text))
            return out
        except Exception as exc:  # noqa: BLE001
            log.warning("硬字幕 OCR 识别失败：%s: %s", type(exc).__name__, exc)
            return None


def has_chinese_hard_subtitle(video_path: str, duration: float = 0.0) -> bool:
    """抽帧识别画面上的中文硬字幕。无法识别或失败时返回 False。"""
    if not ocr_available():
        return False
    if duration <= 0:
        try:
            from . import audio

            duration = float(audio.probe_media(video_path).duration)
        except Exception:  # noqa: BLE001
            return False
    stamps = sample_timestamps(duration)
    if not stamps:
        return False
    frames: list[list[str]] = []
    failed = 0
    started = time.monotonic()
    for ts in stamps:
        data = _extract_crop(video_path, ts)
        if data is None:
            failed += 1
            continue
        texts = _ocr_image(data)
        if texts is None:
            failed += 1
            continue
        frames.append(texts)
    if len(frames) < 2:
        log.info(
            "硬字幕检测跳过：%s（抽帧/识别成功 %s/%s）",
            os.path.basename(video_path), len(frames), len(stamps),
        )
        return False
    hit = looks_like_chinese_subtitles(frames)
    zh_frames = 0
    for texts in frames:
        han, kana = frame_text_stats(texts)
        if han >= 2 and kana == 0:
            zh_frames += 1
    log.info(
        "硬字幕检测：%s → %s（中文帧 %s/%s，耗时 %.1fs）",
        os.path.basename(video_path), "命中" if hit else "未命中",
        zh_frames, len(frames), time.monotonic() - started,
    )
    return hit
