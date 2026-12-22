"""faster-whisper CPU 转写引擎（CTranslate2 int8 量化）。"""

from __future__ import annotations

import logging
import os
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..config import Settings, resolved_model_dir
from .base import AbortCheck, ProgressCallback, Transcriber, TranscribeResult, TranscriptSegment

log = logging.getLogger("subharbor.whisper")

# 官方 CTranslate2 转换模型的体积参考（MB，int8 量化后大致占用）
MODEL_DOWNLOAD_MB = {
    "tiny": 75, "base": 145, "small": 460, "medium": 1500,
    "large-v3": 3000, "sensevoice": 240,
}
MODEL_LABELS = {
    "tiny": "Tiny · 最快，约 75 MB",
    "base": "Base · 均衡，约 145 MB",
    "small": "Small · 推荐，约 460 MB",
    "medium": "Medium · 更准，约 1.5 GB",
    "sensevoice": "SenseVoice · 粤语/中文专用，约 240 MB",
}

_MODEL_CACHE: dict[tuple, Any] = {}
_MODEL_LOCKS: dict[tuple, threading.Lock] = {}
_CACHE_LOCK = threading.Lock()

# 语音段检测与分组参数：先做分块自动增益，避免轻声对白被 VAD 漏检；
# 语音段按时间间隙拆组，各组独立识别后再映射回原始时间轴，避免跨大段静音拼出超长字幕。
_AUDIO_RATE = 16000
_AGC_BLOCK_SECONDS = 10.0
_AGC_TARGET_DB = -20.0
_AGC_MAX_GAIN = 12.0
_VAD_THRESHOLD = 0.25
_VAD_NEG_THRESHOLD = 0.15
_VAD_MIN_SILENCE_MS = 500
_VAD_SPEECH_PAD_MS = 500
_VAD_MAX_SPEECH_SECONDS = 26.0
_GROUP_MAX_SECONDS = 27.0
_GROUP_MAX_GAP_SECONDS = 2.5


def _load_wav_pcm16(path: str | os.PathLike) -> np.ndarray | None:
    """读取 16kHz 单声道 16bit WAV 并转成 [-1, 1] 浮点数组；格式不符或读取失败返回 None。"""
    try:
        with wave.open(str(path), "rb") as reader:
            if (
                reader.getframerate() != _AUDIO_RATE
                or reader.getnchannels() != 1
                or reader.getsampwidth() != 2
            ):
                return None
            raw = reader.readframes(reader.getnframes())
    except (OSError, wave.Error, EOFError):
        return None
    if not raw:
        return None
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def _normalize_levels(audio: np.ndarray) -> np.ndarray:
    """按 10 秒分块做自动增益，把过轻的段落拉到可检测电平，同时避免削波。"""
    block = int(_AGC_BLOCK_SECONDS * _AUDIO_RATE)
    target = 10 ** (_AGC_TARGET_DB / 20.0)
    out = np.empty_like(audio)
    for start in range(0, len(audio), block):
        piece = audio[start:start + block]
        if not len(piece):
            continue
        rms = float(np.sqrt(np.mean(np.square(piece, dtype=np.float64))))
        gain = min(_AGC_MAX_GAIN, target / max(rms, 1e-6))
        peak = float(np.max(np.abs(piece)))
        if peak > 0:
            gain = min(gain, 0.99 / peak)
        out[start:start + block] = np.clip(piece * gain, -1.0, 1.0)
    return out


def _split_speech_groups(
    chunks: list[dict], *, max_group_samples: int, max_gap_samples: int
) -> list[list[dict]]:
    """把语音段按最大拼接时长与最大间隙分组，返回分组列表。"""
    groups: list[list[dict]] = []
    current: list[dict] = []
    current_len = 0
    prev_end: int | None = None
    for chunk in chunks:
        length = int(chunk["end"]) - int(chunk["start"])
        gap = int(chunk["start"]) - prev_end if prev_end is not None else 0
        if current and (current_len + length > max_group_samples or gap > max_gap_samples):
            groups.append(current)
            current = []
            current_len = 0
        current.append(chunk)
        current_len += length
        prev_end = int(chunk["end"])
    if current:
        groups.append(current)
    return groups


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


def _model_bin_in(directory: Path) -> Path | None:
    """目录本身或下一层子目录里存在 model.bin 时返回其路径。"""
    try:
        direct = directory / "model.bin"
        if direct.is_file():
            return direct
        for nested in directory.glob("*/model.bin"):
            if nested.is_file():
                return nested
    except OSError:
        return None
    return None


def _local_model_candidates(cfg: WhisperConfig) -> list[Path]:
    """手动放置模型时依次查找的目录：配置值本身、模型目录下的 <模型名> 与 faster-whisper-<模型名>。"""
    model = cfg.model.strip()
    root = Path(cfg.download_root)
    base = model.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    candidates: list[Path] = []

    def add(path: Path) -> None:
        if path not in candidates:
            candidates.append(path)

    add(Path(model))
    if base:
        add(root / base)
        if not base.startswith("faster-whisper-"):
            add(root / f"faster-whisper-{base}")
    return candidates


def resolve_local_model(cfg: WhisperConfig) -> Path | None:
    """返回本地模型目录（model.bin 所在目录）；未找到时为 None。"""
    for cand in _local_model_candidates(cfg):
        bin_path = _model_bin_in(cand)
        if bin_path is not None:
            return bin_path.parent
    return None


def is_model_present(cfg: WhisperConfig) -> bool:
    if resolve_local_model(cfg) is not None:
        return True
    return bool(_model_marker_files(cfg))


def _missing_detail(cfg: WhisperConfig) -> str:
    """模型缺失时给出已查找的目录或权限问题说明。"""
    notes: list[str] = []
    checked: list[str] = []
    for cand in _local_model_candidates(cfg):
        if not cand.is_absolute():
            continue
        checked.append(str(cand))
        try:
            st = cand.stat()
        except FileNotFoundError:
            continue
        except PermissionError:
            notes.append(f"无权访问目录 {cand}（容器用户 UID 10001 需要读取权限）")
            continue
        except OSError:
            continue
        if not os.path.isdir(cand):
            continue
        bin_path = cand / "model.bin"
        try:
            if bin_path.is_file() and not os.access(bin_path, os.R_OK):
                notes.append(f"文件 {bin_path} 不可读（容器用户 UID 10001 需要读取权限）")
                continue
        except OSError:
            pass
        nested = False
        if os.access(cand, os.R_OK | os.X_OK):
            try:
                nested = bool(list(cand.glob("*/model.bin")))
            except OSError:
                nested = False
        if not nested:
            notes.append(f"目录 {cand} 存在，但缺少可读的 model.bin")
    if notes:
        return "；".join(dict.fromkeys(notes))
    if checked:
        return "已查找：" + "、".join(checked)
    return ""


def is_model_loaded(cfg: WhisperConfig) -> bool:
    with _CACHE_LOCK:
        return cfg.cache_key in _MODEL_CACHE


def clear_model_cache() -> int:
    with _CACHE_LOCK:
        count = len(_MODEL_CACHE)
        _MODEL_CACHE.clear()
    try:
        from . import sensevoice

        count += sensevoice.clear_model_cache()
    except Exception:  # noqa: BLE001
        pass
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
            local_dir = resolve_local_model(self.cfg)
            model_ref = str(local_dir) if local_dir is not None else self.cfg.model
            log.info("加载 Whisper 模型 %s (%s/%s, threads=%s)", model_ref, self.cfg.device, self.cfg.compute_type, self.cfg.cpu_threads)
            started = time.monotonic()
            try:
                model = WhisperModel(
                    model_ref,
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
                    model_ref,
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
        yue_requested = (language or "").lower() == "yue"
        if yue_requested:
            # 只有 large-v3 系列的词表带 <|yue|>，旧模型回退到 zh（仍按粤语触发翻译）
            try:
                token_id = model.hf_tokenizer.token_to_id("<|yue|>")
            except Exception:  # noqa: BLE001
                token_id = None
            if token_id is None:
                language = "zh"
        with lock:
            if cfg.vad:
                audio = _load_wav_pcm16(audio_path)
                if audio is not None:
                    try:
                        from faster_whisper.vad import (
                            SpeechTimestampsMap, VadOptions, get_speech_timestamps,
                        )
                    except ImportError:
                        pass
                    else:
                        result = self._transcribe_with_vad(
                            model, audio, language, on_progress, abort_check,
                            get_speech_timestamps, VadOptions, SpeechTimestampsMap,
                        )
                        if yue_requested:
                            result.language = "yue"
                        return result
            result = self._transcribe_direct(model, audio_path, language, on_progress, abort_check)
            if yue_requested:
                result.language = "yue"
            return result

    def _transcribe_with_vad(
        self,
        model: Any,
        audio: np.ndarray,
        language: str | None,
        on_progress: ProgressCallback | None,
        abort_check: AbortCheck | None,
        get_speech_timestamps: Any,
        vad_options_cls: Any,
        timestamps_map_cls: Any,
    ) -> TranscribeResult:
        cfg = self.cfg
        normalized = _normalize_levels(audio)
        try:
            options = vad_options_cls(
                threshold=_VAD_THRESHOLD,
                neg_threshold=_VAD_NEG_THRESHOLD,
                min_silence_duration_ms=_VAD_MIN_SILENCE_MS,
                speech_pad_ms=_VAD_SPEECH_PAD_MS,
                max_speech_duration_s=_VAD_MAX_SPEECH_SECONDS,
            )
        except TypeError:
            # 旧版 VadOptions 没有 neg_threshold
            options = vad_options_cls(
                threshold=_VAD_THRESHOLD,
                min_silence_duration_ms=_VAD_MIN_SILENCE_MS,
                speech_pad_ms=_VAD_SPEECH_PAD_MS,
                max_speech_duration_s=_VAD_MAX_SPEECH_SECONDS,
            )
        chunks = get_speech_timestamps(normalized, options)
        if not chunks:
            if on_progress is not None:
                on_progress(1.0, "")
            return TranscribeResult(segments=[], language=language or "", language_probability=0.0)
        groups = _split_speech_groups(
            chunks,
            max_group_samples=int(_GROUP_MAX_SECONDS * _AUDIO_RATE),
            max_gap_samples=int(_GROUP_MAX_GAP_SECONDS * _AUDIO_RATE),
        )
        total_samples = max(1, len(normalized))
        segments_out: list[TranscriptSegment] = []
        detected = language or ""
        language_probability = 0.0
        if not detected:
            detect_fn = getattr(model, "detect_language", None)
            if callable(detect_fn):
                # 单个语音组可能很短，自动检测语言时用前 30 秒语音拼接样本更稳
                limit = int(30.0 * _AUDIO_RATE)
                parts: list[np.ndarray] = []
                collected = 0
                for group in groups:
                    for chunk in group:
                        piece = normalized[int(chunk["start"]):int(chunk["end"])]
                        parts.append(piece)
                        collected += len(piece)
                        if collected >= limit:
                            break
                    if collected >= limit:
                        break
                sample = np.concatenate(parts)[:limit] if parts else normalized[:limit]
                try:
                    lang, prob, _ = detect_fn(audio=sample)
                except Exception:  # noqa: BLE001
                    log.exception("Whisper 语言检测失败，回退到首段检测")
                else:
                    if lang:
                        detected = str(lang)
                        language_probability = float(prob or 0.0)
        for index, group in enumerate(groups):
            if abort_check is not None:
                abort_check()
            piece = np.concatenate([normalized[int(c["start"]):int(c["end"])] for c in group])
            kwargs: dict[str, Any] = {
                "language": detected or None,
                "beam_size": cfg.beam_size,
                "vad_filter": False,
                "condition_on_previous_text": False,
                "temperature": 0.0,
            }
            if cfg.initial_prompt:
                kwargs["initial_prompt"] = cfg.initial_prompt
            segs, info = model.transcribe(piece, **kwargs)
            if index == 0 and language_probability <= 0.0:
                language_probability = float(getattr(info, "language_probability", 0.0) or 0.0)
            if not detected:
                detected = str(getattr(info, "language", "") or "")
            ts_map = timestamps_map_cls(group, _AUDIO_RATE)
            last_text = ""
            for seg in segs:
                if abort_check is not None:
                    abort_check()
                text = (getattr(seg, "text", "") or "").strip()
                if not text:
                    continue
                start = max(0.0, float(ts_map.get_original_time(float(seg.start))))
                end = float(ts_map.get_original_time(float(seg.end), is_end=True))
                segments_out.append(
                    TranscriptSegment(start=start, end=max(start + 0.05, end), text=text)
                )
                last_text = text
            if on_progress is not None:
                frac = min(1.0, max(0.0, float(group[-1]["end"]) / total_samples))
                on_progress(frac, last_text)
        if on_progress is not None:
            on_progress(1.0, "")
        return TranscribeResult(
            segments=segments_out, language=detected, language_probability=language_probability,
        )

    def _transcribe_direct(
        self,
        model: Any,
        audio_path: str,
        language: str | None,
        on_progress: ProgressCallback | None,
        abort_check: AbortCheck | None,
    ) -> TranscribeResult:
        cfg = self.cfg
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
    from .sensevoice import is_sensevoice_model, sensevoice_status

    if is_sensevoice_model(settings.whisper_model):
        return sensevoice_status(settings, data_dir)
    cfg = config_from_settings(settings, data_dir)
    local_dir = resolve_local_model(cfg)
    present = local_dir is not None or bool(_model_marker_files(cfg))
    return {
        "model": cfg.model,
        "device": cfg.device,
        "compute_type": cfg.compute_type,
        "cpu_threads": cfg.cpu_threads,
        "beam_size": cfg.beam_size,
        "vad": cfg.vad,
        "language": cfg.language,
        "model_dir": cfg.download_root,
        "model_path": str(local_dir) if local_dir is not None else "",
        "local_only": cfg.local_only,
        "present": present,
        "loaded": is_model_loaded(cfg),
        "detail": "" if present else _missing_detail(cfg),
        "approx_download_mb": MODEL_DOWNLOAD_MB.get(cfg.model),
    }


def prepare_whisper(settings: Settings, data_dir: str) -> dict[str, Any]:
    """加载（必要时下载）Whisper 模型。可能耗时较长，调用方放到线程里执行。"""
    from .sensevoice import is_sensevoice_model, prepare_sensevoice

    if is_sensevoice_model(settings.whisper_model):
        return prepare_sensevoice(settings, data_dir)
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
