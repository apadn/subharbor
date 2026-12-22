"""SenseVoice Small ONNX 转写引擎（粤语 / 中文优先，CPU 快速推理）。"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from ..config import Settings, resolved_model_dir
from ..languages import cantonese_char_count, looks_like_cantonese
from .base import AbortCheck, ProgressCallback, Transcriber, TranscribeResult, TranscriptSegment
from .whisper import (
    _AUDIO_RATE,
    _load_wav_pcm16,
    _normalize_levels,
    _split_speech_groups,
)

log = logging.getLogger("subharbor.sensevoice")

SENSEVOICE_MODEL = "sensevoice"
SENSEVOICE_REPO = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
SENSEVOICE_FILES = ("model.int8.onnx", "tokens.txt")
SENSEVOICE_DOWNLOAD_MB = 240
_MIN_FILE_BYTES = {
    "model.int8.onnx": 50 * 1024 * 1024,
    "tokens.txt": 10 * 1024,
}

# 语种参数（SenseVoice 支持 auto / zh / en / ja / ko / yue）
_SV_LANGS = {"auto", "zh", "en", "ja", "ko", "yue"}
_SV_VAD_THRESHOLD = 0.25
_SV_VAD_NEG_THRESHOLD = 0.15
_SV_VAD_MIN_SILENCE_MS = 500
_SV_VAD_SPEECH_PAD_MS = 300
_SV_MAX_SPEECH_SECONDS = 8.0
_SV_GROUP_MAX_SECONDS = 8.0
_SV_GROUP_MAX_GAP_SECONDS = 1.2

_SPEECH_TEXT_RE = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7afA-Za-z0-9]"
)
_MODEL_CACHE: dict[tuple, Any] = {}
_MODEL_LOCKS: dict[tuple, threading.Lock] = {}
_CACHE_LOCK = threading.Lock()


def is_sensevoice_model(model: str) -> bool:
    return str(model or "").strip().lower() in {SENSEVOICE_MODEL, "sensevoice-small"}


def sensevoice_model_dir(settings: Settings, data_dir: str) -> Path:
    return Path(resolved_model_dir(settings, data_dir)) / "sensevoice"


def _file_ready(path: Path, min_bytes: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size >= min_bytes
    except OSError:
        return False


def sensevoice_present(model_dir: Path) -> bool:
    return all(
        _file_ready(model_dir / name, _MIN_FILE_BYTES[name]) for name in SENSEVOICE_FILES
    )


def _missing_detail(model_dir: Path) -> str:
    missing = []
    for name in SENSEVOICE_FILES:
        path = model_dir / name
        try:
            st = path.stat()
        except FileNotFoundError:
            missing.append(f"{name}（不存在）")
            continue
        except PermissionError:
            missing.append(f"{name}（无权读取，容器 UID 10001 需要读权限）")
            continue
        except OSError:
            missing.append(f"{name}（无法访问）")
            continue
        if not path.is_file() or st.st_size < _MIN_FILE_BYTES[name]:
            missing.append(f"{name}（文件不完整）")
    if not missing:
        return ""
    return f"目录 {model_dir} 缺少：" + "、".join(missing)


def clean_sense_language(raw: str) -> str:
    """把 SenseVoice 返回的 <|yue|> 之类标签归一化成语言代码。"""
    text = str(raw or "").strip().strip("<>|").strip().lower()
    if not text or text in {"nospeech", "nospeech_token", "none"}:
        return ""
    # 某些版本返回 "<|zh|><|NEUTRAL|>..." 形式
    match = re.search(r"(yue|zh|en|ja|ko)", text)
    return match.group(1) if match else ""


def _candidate_download_bases() -> list[str]:
    bases: list[str] = []
    env_base = os.environ.get("HF_ENDPOINT", "").strip().rstrip("/")
    if env_base:
        bases.append(env_base)
    for base in ("https://hf-mirror.com", "https://huggingface.co"):
        if base not in bases:
            bases.append(base)
    return bases


def _download_file(url: str, dest: Path, min_bytes: int, timeout: float) -> None:
    import httpx

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with httpx.stream(
            "GET", url, follow_redirects=True,
            timeout=httpx.Timeout(30.0, read=timeout),
        ) as resp:
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            with open(part, "wb") as fh:
                for chunk in resp.iter_bytes(1024 * 1024):
                    if chunk:
                        fh.write(chunk)
        size = part.stat().st_size
        if size < min_bytes:
            raise RuntimeError(f"下载文件不完整（{size} 字节）")
        os.replace(part, dest)
    finally:
        try:
            if part.exists():
                part.unlink()
        except OSError:
            pass


def download_sensevoice(model_dir: Path, *, timeout: float = 600.0) -> list[str]:
    """下载 SenseVoice 模型文件到指定目录；返回本次下载的文件名列表。"""
    downloaded: list[str] = []
    bases = _candidate_download_bases()
    for name in SENSEVOICE_FILES:
        dest = model_dir / name
        if _file_ready(dest, _MIN_FILE_BYTES[name]):
            continue
        errors: list[str] = []
        for base in bases:
            url = f"{base}/{SENSEVOICE_REPO}/resolve/main/{name}"
            try:
                log.info("下载 SenseVoice 模型文件 %s（%s）", name, base)
                _download_file(url, dest, _MIN_FILE_BYTES[name], timeout)
                downloaded.append(name)
                break
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{base}: {exc}")
                log.warning("从 %s 下载 %s 失败：%s", base, name, exc)
        else:
            detail = "；".join(errors)
            raise RuntimeError(
                f"SenseVoice 模型文件 {name} 下载失败（{detail}）。"
                f"可手动从 {bases[0]}/{SENSEVOICE_REPO} 下载 {name} 并放到 {model_dir}"
            )
    return downloaded


class SenseVoiceEngine(Transcriber):
    def __init__(self, settings: Settings, data_dir: str):
        self.settings = settings
        self.name = "sensevoice:small:int8"
        self.model_dir = sensevoice_model_dir(settings, data_dir)
        self.model_dir_root = Path(resolved_model_dir(settings, data_dir))
        self.threads = max(1, int(settings.whisper_cpu_threads or 1))
        mode = (settings.whisper_language or "auto").strip().lower()
        self.language_mode = mode if mode in _SV_LANGS else "auto"

    @property
    def _cache_key(self) -> tuple:
        return (str(self.model_dir), self.threads, self.language_mode)

    def _get_runtime(self) -> tuple[Any, threading.Lock]:
        key = self._cache_key
        with _CACHE_LOCK:
            model = _MODEL_CACHE.get(key)
            lock = _MODEL_LOCKS.setdefault(key, threading.Lock())
            if model is not None:
                return model, lock
        with lock:
            with _CACHE_LOCK:
                if key in _MODEL_CACHE:
                    return _MODEL_CACHE[key], lock
            if not sensevoice_present(self.model_dir):
                raise RuntimeError(
                    "SenseVoice 模型文件缺失：" + (_missing_detail(self.model_dir) or str(self.model_dir))
                )
            try:
                import sherpa_onnx
            except ImportError as exc:  # pragma: no cover - 镜像内已安装
                raise RuntimeError("未安装 sherpa-onnx，请使用官方镜像或安装 requirements.txt") from exc
            log.info(
                "加载 SenseVoice 模型 %s（threads=%s, language=%s）",
                self.model_dir, self.threads, self.language_mode,
            )
            started = time.monotonic()
            recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(self.model_dir / "model.int8.onnx"),
                tokens=str(self.model_dir / "tokens.txt"),
                num_threads=self.threads,
                use_itn=True,
                language=self.language_mode,
                debug=False,
                provider="cpu",
            )
            with _CACHE_LOCK:
                _MODEL_CACHE[key] = recognizer
            log.info("SenseVoice 模型就绪，用时 %.1fs", time.monotonic() - started)
            return recognizer, lock

    def ensure_loaded(self) -> None:
        self._get_runtime()

    def transcribe(
        self,
        audio_path: str,
        *,
        on_progress: ProgressCallback | None = None,
        abort_check: AbortCheck | None = None,
    ) -> TranscribeResult:
        model, lock = self._get_runtime()
        with lock:
            audio = _load_wav_pcm16(audio_path)
            if audio is None:
                raise RuntimeError("SenseVoice 需要 16kHz 单声道 16bit WAV 音频")
            return self._decode(model, audio, on_progress, abort_check)

    def _decode(
        self,
        recognizer: Any,
        audio: np.ndarray,
        on_progress: ProgressCallback | None,
        abort_check: AbortCheck | None,
    ) -> TranscribeResult:
        from faster_whisper.vad import SpeechTimestampsMap, VadOptions, get_speech_timestamps

        normalized = _normalize_levels(audio)
        try:
            options = VadOptions(
                threshold=_SV_VAD_THRESHOLD,
                neg_threshold=_SV_VAD_NEG_THRESHOLD,
                min_silence_duration_ms=_SV_VAD_MIN_SILENCE_MS,
                speech_pad_ms=_SV_VAD_SPEECH_PAD_MS,
                max_speech_duration_s=_SV_MAX_SPEECH_SECONDS,
            )
        except TypeError:
            options = VadOptions(
                threshold=_SV_VAD_THRESHOLD,
                min_silence_duration_ms=_SV_VAD_MIN_SILENCE_MS,
                speech_pad_ms=_SV_VAD_SPEECH_PAD_MS,
                max_speech_duration_s=_SV_MAX_SPEECH_SECONDS,
            )
        chunks = get_speech_timestamps(normalized, options)
        if not chunks:
            if on_progress is not None:
                on_progress(1.0, "")
            lang = self.language_mode if self.language_mode != "auto" else ""
            return TranscribeResult(segments=[], language=lang, language_probability=0.0)

        groups = _split_speech_groups(
            chunks,
            max_group_samples=int(_SV_GROUP_MAX_SECONDS * _AUDIO_RATE),
            max_gap_samples=int(_SV_GROUP_MAX_GAP_SECONDS * _AUDIO_RATE),
        )
        total_samples = max(1, len(normalized))
        segments_out: list[TranscriptSegment] = []
        votes: dict[str, int] = {}
        all_text_parts: list[str] = []
        last_text = ""
        for group in groups:
            if abort_check is not None:
                abort_check()
            piece = np.concatenate(
                [normalized[int(c["start"]):int(c["end"])] for c in group]
            ).astype(np.float32, copy=False)
            stream = recognizer.create_stream()
            stream.accept_waveform(_AUDIO_RATE, piece)
            recognizer.decode_stream(stream)
            result = stream.result
            text = str(getattr(result, "text", "") or "").strip()
            if not _SPEECH_TEXT_RE.search(text):
                continue
            lang = clean_sense_language(getattr(result, "lang", ""))
            if lang:
                votes[lang] = votes.get(lang, 0) + 1
            ts_map = SpeechTimestampsMap(group, _AUDIO_RATE)
            start = max(0.0, float(ts_map.get_original_time(0.0)))
            end = float(ts_map.get_original_time(len(piece) / _AUDIO_RATE, is_end=True))
            segments_out.append(
                TranscriptSegment(start=start, end=max(start + 0.05, end), text=text)
            )
            all_text_parts.append(text)
            last_text = text
            if on_progress is not None:
                frac = min(1.0, max(0.0, float(group[-1]["end"]) / total_samples))
                on_progress(frac, last_text)

        detected = max(votes, key=votes.get) if votes else ""
        all_text = "".join(all_text_parts)
        if self.language_mode == "yue":
            detected = "yue"
        elif detected == "zh" and looks_like_cantonese(all_text):
            detected = "yue"
        elif not detected and self.language_mode != "auto":
            detected = self.language_mode
        if not detected and all_text:
            detected = "yue" if looks_like_cantonese(all_text) else "zh"
        if on_progress is not None:
            on_progress(1.0, "")
        return TranscribeResult(
            segments=segments_out,
            language=detected,
            language_probability=0.99 if detected else 0.0,
        )


def is_model_loaded(settings: Settings, data_dir: str) -> bool:
    engine = SenseVoiceEngine(settings, data_dir)
    with _CACHE_LOCK:
        return engine._cache_key in _MODEL_CACHE


def clear_model_cache() -> int:
    with _CACHE_LOCK:
        count = len(_MODEL_CACHE)
        _MODEL_CACHE.clear()
    return count


def sensevoice_status(settings: Settings, data_dir: str) -> dict[str, Any]:
    model_dir = sensevoice_model_dir(settings, data_dir)
    present = sensevoice_present(model_dir)
    return {
        "model": settings.whisper_model,
        "device": "cpu",
        "compute_type": "int8",
        "cpu_threads": settings.whisper_cpu_threads,
        "beam_size": settings.whisper_beam_size,
        "vad": True,
        "language": settings.whisper_language,
        "model_dir": resolved_model_dir(settings, data_dir),
        "model_path": str(model_dir) if present else "",
        "local_only": settings.whisper_local_only,
        "present": present,
        "loaded": is_model_loaded(settings, data_dir),
        "detail": "" if present else _missing_detail(model_dir),
        "approx_download_mb": SENSEVOICE_DOWNLOAD_MB,
    }


def prepare_sensevoice(settings: Settings, data_dir: str) -> dict[str, Any]:
    """下载（缺失时）并加载 SenseVoice 模型。可能耗时较长，调用方放到线程里执行。"""
    model_dir = sensevoice_model_dir(settings, data_dir)
    started = time.monotonic()
    try:
        if not sensevoice_present(model_dir):
            if settings.whisper_local_only:
                raise RuntimeError(
                    f"本地模式已开启，但 SenseVoice 模型尚未下载到 {model_dir}"
                )
            download_sensevoice(model_dir)
        engine = SenseVoiceEngine(settings, data_dir)
        engine.ensure_loaded()
        return {
            "ok": True,
            "present": True,
            "loaded": True,
            "model": settings.whisper_model,
            "model_dir": resolved_model_dir(settings, data_dir),
            "model_path": str(model_dir),
            "elapsed_seconds": round(time.monotonic() - started, 2),
        }
    except Exception as exc:  # noqa: BLE001
        log.exception("准备 SenseVoice 模型失败")
        return {
            "ok": False,
            "present": sensevoice_present(model_dir),
            "loaded": False,
            "model": settings.whisper_model,
            "model_dir": resolved_model_dir(settings, data_dir),
            "model_path": str(model_dir),
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "error": str(exc),
        }
