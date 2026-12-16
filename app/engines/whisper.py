"""faster-whisper CPU 转写引擎（CTranslate2 int8 量化）。"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import Settings, resolved_model_dir
from .base import AbortCheck, ProgressCallback, Transcriber, TranscribeResult, TranscriptSegment

log = logging.getLogger("subharbor.whisper")

# 官方 CTranslate2 转换模型的体积参考（MB，int8 量化后大致占用）
MODEL_DOWNLOAD_MB = {"tiny": 75, "base": 145, "small": 460, "medium": 1500, "large-v3": 3000}
MODEL_LABELS = {
    "tiny": "Tiny · 最快，约 75 MB",
    "base": "Base · 均衡，约 145 MB",
    "small": "Small · 推荐，约 460 MB",
    "medium": "Medium · 更准，约 1.5 GB",
}

_MODEL_CACHE: dict[tuple, Any] = {}
_MODEL_LOCKS: dict[tuple, threading.Lock] = {}
_CACHE_LOCK = threading.Lock()


@dataclass(frozen=True)
class WhisperConfig:
    model: str
    device: str
    compute_type: str
    cpu_threads: int
    beam_size: int
    vad: bool
    language: str
    initial_prompt: str
    download_root: str
    local_only: bool

    @property
    def cache_key(self) -> tuple:
        return (
            self.model, self.device, self.compute_type, self.cpu_threads,
            self.download_root, self.local_only,
        )


def config_from_settings(settings: Settings, data_dir: str) -> WhisperConfig:
    return WhisperConfig(
        model=settings.whisper_model.strip(),
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
        cpu_threads=settings.whisper_cpu_threads,
        beam_size=settings.whisper_beam_size,
        vad=settings.whisper_vad,
        language=settings.whisper_language or "auto",
        initial_prompt=settings.whisper_initial_prompt.strip(),
        download_root=resolved_model_dir(settings, data_dir),
        local_only=settings.whisper_local_only,
    )


def _repo_dir_name(model: str) -> str:
    repo = model if "/" in model else f"Systran/faster-whisper-{model}"
    return "models--" + repo.replace("/", "--")


def _model_marker_files(cfg: WhisperConfig) -> list[Path]:
    base = Path(cfg.download_root) / _repo_dir_name(cfg.model) / "snapshots"
    if not base.is_dir():
        return []
    return [p for p in base.glob("*/model.bin") if p.is_file()]


def is_model_present(cfg: WhisperConfig) -> bool:
    local_dir = Path(cfg.model)
    if local_dir.is_dir():
        if (local_dir / "model.bin").is_file():
            return True
        if list(local_dir.glob("*/model.bin")):
            return True
    return bool(_model_marker_files(cfg))


def is_model_loaded(cfg: WhisperConfig) -> bool:
    with _CACHE_LOCK:
        return cfg.cache_key in _MODEL_CACHE


def clear_model_cache() -> int:
    with _CACHE_LOCK:
        count = len(_MODEL_CACHE)
        _MODEL_CACHE.clear()
    return count


class WhisperEngine(Transcriber):
    def __init__(self, cfg: WhisperConfig):
        self.cfg = cfg
        self.name = f"faster-whisper:{cfg.model}:{cfg.compute_type}"

    def _get_runtime(self) -> tuple[Any, threading.Lock]:
        key = self.cfg.cache_key
        with _CACHE_LOCK:
            model = _MODEL_CACHE.get(key)
            lock = _MODEL_LOCKS.setdefault(key, threading.Lock())
            if model is not None:
                return model, lock
        # 模型加载/下载较慢，不占全局缓存锁；同一配置用 per-key 锁串行
        with lock:
            with _CACHE_LOCK:
                if key in _MODEL_CACHE:
                    return _MODEL_CACHE[key], lock
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover - 镜像内已安装
                raise RuntimeError("未安装 faster-whisper，请使用官方镜像或安装 requirements.txt") from exc
            if self.cfg.local_only and not is_model_present(self.cfg):
                raise RuntimeError(
                    f"本地模式已开启，但模型 {self.cfg.model} 尚未下载到 {self.cfg.download_root}"
                )
            os.makedirs(self.cfg.download_root, exist_ok=True)
            log.info("加载 Whisper 模型 %s (%s/%s, threads=%s)", self.cfg.model, self.cfg.device, self.cfg.compute_type, self.cfg.cpu_threads)
            started = time.monotonic()
            try:
                model = WhisperModel(
                    self.cfg.model,
                    device=self.cfg.device,
                    compute_type=self.cfg.compute_type,
                    cpu_threads=self.cfg.cpu_threads,
                    download_root=self.cfg.download_root,
                    local_files_only=self.cfg.local_only,
                )
            except TypeError:
                # 兼容旧版 faster-whisper（没有 local_files_only 参数）
                if self.cfg.local_only:
                    raise
                model = WhisperModel(
                    self.cfg.model,
                    device=self.cfg.device,
                    compute_type=self.cfg.compute_type,
                    cpu_threads=self.cfg.cpu_threads,
                    download_root=self.cfg.download_root,
                )
            with _CACHE_LOCK:
                _MODEL_CACHE[key] = model
            log.info("Whisper 模型就绪，用时 %.1fs", time.monotonic() - started)
            return model, lock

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
        cfg = self.cfg
        language = None if cfg.language in ("", "auto") else cfg.language
        kwargs: dict[str, Any] = {
            "language": language,
            "beam_size": cfg.beam_size,
            "vad_filter": cfg.vad,
            "condition_on_previous_text": False,
            "temperature": 0.0,
        }
        if cfg.vad:
            kwargs["vad_parameters"] = {"min_silence_duration_ms": 500}
        if cfg.initial_prompt:
            kwargs["initial_prompt"] = cfg.initial_prompt

        segments_out: list[TranscriptSegment] = []
        with lock:
            segments, info = model.transcribe(audio_path, **kwargs)
            duration = float(getattr(info, "duration", 0.0) or 0.0)
            last_report = 0.0
            for seg in segments:
                if abort_check is not None:
                    abort_check()
                text = (getattr(seg, "text", "") or "").strip()
                if text:
                    segments_out.append(
                        TranscriptSegment(start=float(seg.start), end=float(seg.end), text=text)
                    )
                if on_progress is not None:
                    now = time.monotonic()
                    if now - last_report >= 0.5:
                        last_report = now
                        frac = 0.0
                        if duration > 0:
                            frac = min(1.0, max(0.0, float(seg.end) / duration))
                        on_progress(frac, text)
            if on_progress is not None:
                on_progress(1.0, "")
        return TranscribeResult(
            segments=segments_out,
            language=str(getattr(info, "language", "") or ""),
            language_probability=float(getattr(info, "language_probability", 0.0) or 0.0),
        )


def whisper_status(settings: Settings, data_dir: str) -> dict[str, Any]:
    cfg = config_from_settings(settings, data_dir)
    present = is_model_present(cfg)
    return {
        "model": cfg.model,
        "device": cfg.device,
        "compute_type": cfg.compute_type,
        "cpu_threads": cfg.cpu_threads,
        "beam_size": cfg.beam_size,
        "vad": cfg.vad,
        "language": cfg.language,
        "model_dir": cfg.download_root,
        "local_only": cfg.local_only,
        "present": present,
        "loaded": is_model_loaded(cfg),
        "approx_download_mb": MODEL_DOWNLOAD_MB.get(cfg.model),
    }


def prepare_whisper(settings: Settings, data_dir: str) -> dict[str, Any]:
    """加载（必要时下载）Whisper 模型。可能耗时较长，调用方放到线程里执行。"""
    cfg = config_from_settings(settings, data_dir)
    engine = WhisperEngine(cfg)
    started = time.monotonic()
    try:
        engine.ensure_loaded()
        return {
            "ok": True,
            "present": True,
            "loaded": True,
            "model": cfg.model,
            "model_dir": cfg.download_root,
            "elapsed_seconds": round(time.monotonic() - started, 2),
        }
    except Exception as exc:  # noqa: BLE001
        log.exception("准备 Whisper 模型失败")
        return {
            "ok": False,
            "present": is_model_present(cfg),
            "loaded": False,
            "model": cfg.model,
            "model_dir": cfg.download_root,
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "error": str(exc),
        }
