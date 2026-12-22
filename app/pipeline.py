"""字幕生成流水线：探测 → 提取音频 → 分块转写 → 批量翻译 → 写 SRT。

每个阶段都把结果原子写入任务工作目录（检查点），失败/取消/服务重启后
重新执行时可从已完成的分块或翻译批次继续。翻译结果同时写入 SQLite 缓存。
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import shutil
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import audio, db, hard_subtitle
from .exclusions import is_excluded
from .engines import TranslationFormatError, TranslatorError, build_transcriber, build_translator
from .languages import find_video_chinese_subtitle, looks_like_cantonese, subtitle_file_is_chinese
from .subtitle import Segment, build_srt, clean_line

if TYPE_CHECKING:  # pragma: no cover
    from .context import AppContext

log = logging.getLogger("subharbor.pipeline")

STAGE_PROGRESS = {
    "probe": 0.03, "audio": 0.10, "transcribe": 0.62,
    "translate": 0.95, "write": 0.99, "done": 1.0,
}

TASK_UPDATE_FIELDS = {
    "status", "stage", "progress", "message", "error", "source_language", "output_path",
    "work_dir", "chunk_total", "chunks_done", "segment_total", "segments_translated",
    "duration_seconds", "engine", "started_at", "finished_at", "next_run_at",
    "cancel_requested", "attempts", "media_id",
}


class TaskCancelled(Exception):
    """用户请求取消。"""


class TaskInterrupted(Exception):
    """服务停止，任务需要退回队列等待恢复。"""


class PermanentError(Exception):
    """不可恢复错误，任务直接失败。"""


class TransientError(Exception):
    """可重试错误（翻译服务不可用、输出格式异常等）。"""


# --------------------------------------------------------------------------- utils
def atomic_write_text(path: str | os.PathLike, text: str, *, fsync: bool = False) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            if fsync:
                os.fsync(fh.fileno())
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def atomic_write_json(path: str | os.PathLike, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1))


def read_json(path: str | os.PathLike) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def make_batches(texts: list[str], batch_size: int, batch_chars: int) -> list[list[int]]:
    """按条数和字符数切分翻译批次。单条超长文本独占一批。"""
    batches: list[list[int]] = []
    current: list[int] = []
    chars = 0
    for idx, text in enumerate(texts):
        length = len(text)
        if current and (len(current) >= batch_size or chars + length > batch_chars):
            batches.append(current)
            current = []
            chars = 0
        current.append(idx)
        chars += length
    if current:
        batches.append(current)
    return batches


def is_cantonese_language(language: str) -> bool:
    return (language or "").strip().lower().startswith(("yue", "cantonese"))


def effective_translate_hint(settings, language: str) -> str:
    """翻译提示词：粤语对白追加口语转书面语/纠错要求。"""
    hint = (settings.translate_hint or "").strip()
    if not is_cantonese_language(language):
        return hint
    target = settings.translate_target
    extra = (
        "源台词是粤语口语的语音识别结果，可能夹带粤语用字（唔、嘅、咗、喺、佢、哋、啲等）"
        f"和同音误字。请结合上下文推断原意，译为通顺地道的{target}书面语字幕，"
        "不要保留粤语口语用字或拼音；人名、地名前后保持一致。"
    )
    return f"{hint}；{extra}" if hint else extra


def translation_cache_key(settings, text: str, hint: str | None = None) -> str:
    raw = "\x1f".join([
        settings.translator_backend,
        settings.translator_model.strip(),
        settings.translate_target,
        settings.translate_hint.strip() if hint is None else hint,
        text,
    ])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def resolve_output_path(video_path: str, settings, previous_output: str = "") -> str:
    """决定字幕输出路径；同名 .srt 已存在且不是中文时自动退让避免覆盖用户字幕。"""
    directory = os.path.dirname(video_path) or "."
    stem = os.path.splitext(os.path.basename(video_path))[0]
    candidate = os.path.join(directory, stem + settings.output_suffix)
    if previous_output and os.path.normpath(candidate) == os.path.normpath(previous_output):
        return candidate
    if os.path.exists(candidate) and not subtitle_file_is_chinese(candidate):
        alt = os.path.join(directory, stem + ".zh.srt")
        if not os.path.exists(alt) or subtitle_file_is_chinese(alt):
            return alt
        return os.path.join(directory, stem + ".subharbor.srt")
    return candidate


def _chunks(seq: list[str], size: int):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def _translate_split(translator, texts: list[str], indices: list[int], target: str, hint: str) -> list[str]:
    """翻译指定下标；格式不符时对半拆分重试，单行仍失败才抛出。"""
    try:
        out = translator.translate([texts[i] for i in indices], target=target, hint=hint)
        if len(out) != len(indices):
            raise TranslationFormatError(f"返回 {len(out)} 行，期望 {len(indices)} 行")
        return out
    except TranslationFormatError as exc:
        if len(indices) <= 1:
            raise TranslatorError(f"单行翻译格式异常：{exc}") from exc
        mid = len(indices) // 2
        log.warning("批量翻译格式异常，拆分为 %s + %s 行重试：%s", mid, len(indices) - mid, exc)
        return (
            _translate_split(translator, texts, indices[:mid], target, hint)
            + _translate_split(translator, texts, indices[mid:], target, hint)
        )


class RunControl:
    """协作式控制：检查取消标志与服务停止事件。"""

    def __init__(self, db_path: str, task_id: int, stop_event: threading.Event):
        self.db_path = db_path
        self.task_id = task_id
        self.stop_event = stop_event
        self._last_poll = 0.0
        self._cancel_flag = False

    def _poll(self) -> None:
        now = time.monotonic()
        if now - self._last_poll < 0.35:
            return
        self._last_poll = now
        try:
            with db.session(self.db_path) as conn:
                row = conn.execute(
                    "SELECT cancel_requested FROM tasks WHERE id = ?", (self.task_id,)
                ).fetchone()
        except Exception:  # noqa: BLE001
            return
        self._cancel_flag = bool(row and row[0])

    def abort_reason(self) -> str | None:
        if self.stop_event.is_set():
            return "stop"
        self._poll()
        if self._cancel_flag:
            return "cancel"
        return None

    def check(self) -> None:
        reason = self.abort_reason()
        if reason == "stop":
            raise TaskInterrupted()
        if reason == "cancel":
            raise TaskCancelled()


# --------------------------------------------------------------------------- pipeline
def _skip_translate_for_chinese_source(settings, language: str) -> bool:
    """原始语音已是普通话且目标为简体中文时无需再翻译；粤语需转成规范书面语。"""
    lang = (language or "").strip().lower()
    if is_cantonese_language(lang):
        return False
    return lang.startswith("zh") and settings.translate_target == "简体中文"


class SubtitlePipeline:
    def __init__(self, ctx: "AppContext"):
        self.ctx = ctx

    def _probe_hard_subtitle(self, video: str, settings) -> bool:
        """OCR 检测画面硬字幕，结果按文件指纹缓存到 media.hard_probe。"""
        if not settings.hard_subtitle_detect or not hard_subtitle.ocr_available():
            return False
        try:
            st = os.stat(video)
        except OSError:
            return False
        fp = f"{int(st.st_size)}:{int(st.st_mtime_ns)}"
        with db.session(self.ctx.db_path) as conn:
            row = conn.execute(
                "SELECT hard_probe FROM media WHERE path = ?", (video,)
            ).fetchone()
        cached = hard_subtitle.cached_probe_result(row["hard_probe"] if row else "", fp)
        if cached is not None:
            return cached
        hit = hard_subtitle.has_chinese_hard_subtitle(video)
        if row is not None:
            with db.session(self.ctx.db_path) as conn:
                conn.execute(
                    "UPDATE media SET hard_probe = ? WHERE path = ?",
                    (hard_subtitle.probe_cache_value(fp, hit), video),
                )
        return hit

    def _existing_chinese_subtitle(self, video: str, settings) -> tuple[str, str] | None:
        hit = find_video_chinese_subtitle(video, settings)
        if hit is not None:
            return hit
        if audio.has_embedded_chinese_subtitle(video):
            return "", "embedded"
        if self._probe_hard_subtitle(video, settings):
            return "", "hard"
        return None

    # ------------------------------------------------------------------ entry
    def run(self, task: dict[str, Any], stop_event: threading.Event | None = None) -> None:
        """执行（或续跑）一个已认领的任务。task 需为已置为 running 的最新行。"""
        settings = self.ctx.settings.load()
        task_id = int(task["id"])
        stop_event = stop_event or threading.Event()
        control = RunControl(self.ctx.db_path, task_id, stop_event)
        work_dir = self.ctx.work_dir / f"task-{task_id}"
        state: dict[str, Any] = {"language": "", "segment_total": 0}
        try:
            self._run(task, settings, control, work_dir, state)
        except TaskCancelled:
            self._finish_cancelled(task)
        except TaskInterrupted:
            self._release(task)
        except PermanentError as exc:
            self._finish_failed(task, str(exc))
        except Exception as exc:  # noqa: BLE001
            if isinstance(exc, TranslatorError):
                message = str(exc)
            elif isinstance(exc, TransientError):
                message = str(exc)
            elif isinstance(exc, audio.AudioError):
                message = str(exc)
            else:
                log.exception("任务 #%s 执行异常", task_id)
                message = f"{type(exc).__name__}: {exc}"
            self._handle_retry(task, settings, message)

    # -------------------------------------------------------------------- core
    def _run(self, task: dict[str, Any], settings, control: RunControl, work_dir: Path, state: dict[str, Any]) -> None:
        task_id = int(task["id"])
        video = task["video_path"]
        name = os.path.basename(video)
        if is_excluded(video, settings.exclude_patterns, settings.media_roots):
            self._finish_excluded(task)
            return
        existing = self._existing_chinese_subtitle(video, settings)
        if existing is not None:
            self._finish_skipped(task, existing[0], existing[1])
            return
        work_dir.mkdir(parents=True, exist_ok=True)

        def check_alive() -> None:
            control.check()

        # ---------------- 1. 探测 ----------------
        control.check()
        self._update(task_id, stage="probe", progress=0.01, message="读取媒体信息…", work_dir=str(work_dir))
        if not os.path.isfile(video):
            raise PermanentError("源文件不存在或已被移除")
        out_dir = os.path.dirname(video) or "."
        if not os.access(out_dir, os.W_OK):
            raise PermanentError("媒体目录不可写，请检查 Docker 卷是否以可写方式挂载")
        try:
            info = audio.probe_media(video)
        except audio.AudioError as exc:
            raise PermanentError(str(exc)) from exc
        if info.duration <= 0:
            raise PermanentError("无法获取视频时长，文件可能损坏")
        if not info.has_audio:
            raise PermanentError("视频不包含音频轨道，无法生成字幕")
        duration = float(info.duration)
        chunk_seconds = int(settings.chunk_seconds)
        expected_chunks = max(1, math.ceil(duration / chunk_seconds - 1e-6))
        self._update(
            task_id, stage="probe", progress=0.03, duration_seconds=round(duration, 3),
            chunk_total=expected_chunks,
            message=f"时长 {audio.format_duration(duration)}，准备提取音频",
        )

        # ---------------- 2. 提取音频 + 分块 ----------------
        control.check()
        wav_path = work_dir / "audio.wav"
        chunks_dir = work_dir / "chunks"
        if not (wav_path.exists() and wav_path.stat().st_size > 44):
            self._update(task_id, stage="audio", progress=0.04, message="提取音频（16kHz 单声道）… 0%")

            def on_audio_progress(frac: float) -> None:
                control.check()
                frac = min(1.0, max(0.0, float(frac)))
                self._update(
                    task_id, stage="audio", progress=round(0.04 + 0.05 * frac, 4),
                    message=f"提取音频（16kHz 单声道）… {int(frac * 100)}%",
                )

            audio.extract_audio(
                video, str(wav_path), sample_rate=16000, timeout=7200,
                abort_check=control.abort_reason,
                on_progress=on_audio_progress, total_duration=duration,
            )
        control.check()
        self._update(task_id, stage="audio", progress=0.09, message="切分音频分段…")
        chunk_files = self._ensure_chunks(wav_path, chunks_dir, work_dir, chunk_seconds)
        chunk_total = len(chunk_files)
        self._update(task_id, stage="audio", progress=0.10, chunk_total=chunk_total, message=f"音频已切分为 {chunk_total} 段")

        # ---------------- 3. 分块转写 ----------------
        control.check()
        transcriber = build_transcriber(settings, str(self.ctx.data_dir))
        last_ui = [0.0]
        self._update(task_id, stage="transcribe", progress=max(0.10, STAGE_PROGRESS["audio"] + 0.01), message="加载语音识别引擎…")

        for idx, chunk_path in enumerate(chunk_files):
            result_path = chunks_dir / f"transcript_{idx:04d}.json"
            if result_path.exists():
                continue
            control.check()

            def on_progress(frac: float, _text: str, idx: int = idx) -> None:
                control.check()
                now = time.monotonic()
                if now - last_ui[0] < 0.7 and frac < 1.0:
                    return
                last_ui[0] = now
                frac = min(1.0, max(0.0, float(frac)))
                overall = 0.12 + 0.50 * ((idx + frac) / chunk_total)
                pct = int(round(overall * 100))
                self._update(
                    task_id, stage="transcribe", progress=round(overall, 4), chunks_done=idx,
                    message=f"语音识别 · 第 {idx + 1}/{chunk_total} 段 · {pct}%",
                )

            result = transcriber.transcribe(chunk_path, on_progress=on_progress, abort_check=control.check)
            control.check()
            offset = idx * chunk_seconds
            segs: list[dict[str, Any]] = []
            for seg in result.segments:
                text = clean_line(seg.text)
                if not text:
                    continue
                start = round(max(0.0, float(seg.start) + offset), 3)
                end = round(max(start + 0.05, float(seg.end) + offset), 3)
                segs.append({"start": start, "end": end, "text": text})
            # 粤语/普通话混合片：任一份分块出现粤语就整体按粤语处理，确保进入翻译
            chunk_language = "yue" if (
                is_cantonese_language(result.language)
                or looks_like_cantonese("".join(seg["text"] for seg in segs))
            ) else str(result.language or "")
            atomic_write_json(result_path, {
                "chunk": idx, "offset": offset, "language": chunk_language,
                "language_probability": round(float(result.language_probability or 0.0), 4),
                "segments": segs,
            })
            if chunk_language:
                if not state["language"] or is_cantonese_language(chunk_language):
                    state["language"] = chunk_language
            done = idx + 1
            self._update(
                task_id, stage="transcribe",
                progress=round(0.12 + 0.50 * (done / chunk_total), 4),
                chunks_done=done, source_language=state["language"],
                message=f"已识别 {done}/{chunk_total} 段音频",
            )

        # ---------------- 4. 汇总识别结果 ----------------
        control.check()
        segments: list[dict[str, Any]] = []
        first_language = ""
        cantonese_chunks = False
        for idx in range(chunk_total):
            data = read_json(chunks_dir / f"transcript_{idx:04d}.json")
            if not isinstance(data, dict):
                raise TransientError(f"第 {idx + 1} 段识别结果缺失，准备重试")
            chunk_lang = str(data.get("language") or "")
            if chunk_lang and not first_language:
                first_language = chunk_lang
            chunk_texts: list[str] = []
            for item in data.get("segments", []):
                text = clean_line(item.get("text", ""))
                if text:
                    segments.append({"start": float(item["start"]), "end": float(item["end"]), "text": text})
                    chunk_texts.append(text)
            if is_cantonese_language(chunk_lang) or looks_like_cantonese("".join(chunk_texts)):
                cantonese_chunks = True
        if cantonese_chunks:
            state["language"] = "yue"
        elif first_language:
            state["language"] = first_language
        if not segments:
            raise PermanentError("未识别到可用语音，未生成字幕")
        n = len(segments)
        state["segment_total"] = n
        self._update(
            task_id, stage="translate", progress=0.62, chunks_done=chunk_total,
            segment_total=n, segments_translated=0, source_language=state["language"],
            message=f"识别完成，共 {n} 条字幕",
        )

        # 转写期间外部可能补上了中文字幕，翻译前再检查一次
        existing = self._existing_chinese_subtitle(video, settings)
        if existing is not None:
            self._finish_skipped(task, existing[0], existing[1])
            return

        # ---------------- 5. 翻译 ----------------
        translations: list[str | None] = [None] * n
        if settings.translator_backend == "none":
            self._update(task_id, stage="translate", progress=0.90, segments_translated=n, message="未启用翻译，使用识别原文")
        elif _skip_translate_for_chinese_source(settings, state["language"]):
            self._update(task_id, stage="translate", progress=0.90, segments_translated=n, message="识别语言为中文，跳过翻译")
        else:
            translations = self._translate_all(
                task, settings, control, work_dir, segments, state["language"]
            )

        # ---------------- 6. 写入 SRT ----------------
        control.check()
        self._update(task_id, stage="write", progress=0.97, message="写入字幕文件…")
        output_path = resolve_output_path(video, settings, task.get("output_path") or "")
        seg_objs = [
            Segment(start=s["start"], end=s["end"], text=s["text"], translated=translations[i])
            for i, s in enumerate(segments)
        ]
        content = build_srt(seg_objs, bilingual=settings.bilingual)
        if not content.strip():
            raise PermanentError("字幕内容为空，未写入文件")
        atomic_write_text(output_path, content, fsync=True)
        if not settings.keep_temp_files:
            shutil.rmtree(work_dir, ignore_errors=True)

        if str(settings.whisper_model).strip().lower() in {"sensevoice", "sensevoice-small"}:
            engine = "sensevoice:small:int8"
        else:
            engine = f"faster-whisper:{settings.whisper_model}:{settings.whisper_compute_type}"
        if settings.translator_backend != "none":
            engine += f"+{settings.translator_backend}:{settings.translator_model}"
        finished = time.time()
        self._update(
            task_id, status="done", stage="done", progress=1.0,
            message=f"已完成 · {n} 条字幕", error="", output_path=output_path,
            finished_at=finished, engine=engine, segments_translated=n,
            source_language=state["language"], duration_seconds=round(duration, 3),
            cancel_requested=0,
        )
        with db.session(self.ctx.db_path) as conn:
            conn.execute(
                "UPDATE media SET status = 'has_zh', subtitle_path = ?, subtitle_kind = 'generated', "
                "task_id = ?, last_seen = ? WHERE path = ?",
                (output_path, task_id, finished, video),
            )
        db.add_event(
            self.ctx.db_path, f"字幕已生成：{name}（{n} 条）", kind="task", task_id=task_id,
        )

    # ------------------------------------------------------------------ chunks
    def _ensure_chunks(self, wav_path: Path, chunks_dir: Path, work_dir: Path, chunk_seconds: int) -> list[str]:
        """校验/生成音频分块与元数据。分段时长变更时清理旧的派生检查点。"""
        meta = read_json(chunks_dir / "meta.json")
        total = audio.wav_duration(str(wav_path))
        expected = max(1, math.ceil(total / chunk_seconds - 1e-6))
        valid = (
            isinstance(meta, dict)
            and meta.get("chunk_seconds") == chunk_seconds
            and meta.get("count") == expected
            and all((chunks_dir / f"chunk_{i:04d}.wav").exists() for i in range(expected))
        )
        if valid:
            return [str(chunks_dir / f"chunk_{i:04d}.wav") for i in range(expected)]
        if chunks_dir.exists():
            shutil.rmtree(chunks_dir, ignore_errors=True)
        translate_dir = work_dir / "translate"
        if translate_dir.exists():
            shutil.rmtree(translate_dir, ignore_errors=True)
        files = audio.split_wav(str(wav_path), str(chunks_dir), chunk_seconds)
        atomic_write_json(chunks_dir / "meta.json", {"chunk_seconds": chunk_seconds, "count": len(files)})
        return files

    # --------------------------------------------------------------- translate
    def _translate_all(
        self, task: dict[str, Any], settings, control: RunControl, work_dir: Path,
        segments: list[dict[str, Any]], language: str = "",
    ) -> list[str]:
        task_id = int(task["id"])
        texts = [s["text"] for s in segments]
        n = len(texts)
        hint = effective_translate_hint(settings, language)
        cantonese = is_cantonese_language(language)
        keys = [translation_cache_key(settings, t, hint) for t in texts]
        cache = self._cache_get_many(keys)
        translate_dir = work_dir / "translate"
        translate_dir.mkdir(parents=True, exist_ok=True)
        batches = make_batches(texts, settings.translator_batch_size, settings.translator_batch_chars)
        translator = None
        done_count = 0
        last_ui = 0.0
        final: list[str | None] = [None] * n

        for bi, idxs in enumerate(batches):
            control.check()
            batch_path = translate_dir / f"batch_{bi:04d}.json"
            checkpoint: dict[int, str] = {}
            saved = read_json(batch_path) if batch_path.exists() else None
            if isinstance(saved, dict):
                for raw_idx, value in (saved.get("items") or {}).items():
                    try:
                        i = int(raw_idx)
                    except (TypeError, ValueError):
                        continue
                    if i in idxs and isinstance(value, str) and clean_line(value):
                        checkpoint[i] = clean_line(value)

            resolved: dict[int, str] = {}
            needed: list[int] = []
            for i in idxs:
                if i in checkpoint:
                    resolved[i] = checkpoint[i]
                elif keys[i] in cache and clean_line(cache[keys[i]]):
                    resolved[i] = clean_line(cache[keys[i]])
                else:
                    needed.append(i)

            if needed:
                if translator is None:
                    translator = build_translator(settings)
                outputs = _translate_split(
                    translator, texts, needed, settings.translate_target, hint
                )
                new_items: list[tuple[str, str, str]] = []
                for i, translated in zip(needed, outputs):
                    value = clean_line(translated)
                    if not value:
                        raise TranslatorError("翻译服务返回了空译文")
                    resolved[i] = value
                    checkpoint[i] = value
                    cache[keys[i]] = value
                    new_items.append((keys[i], texts[i], value))
                self._cache_put_many(new_items, settings)
                atomic_write_json(batch_path, {
                    "batch": bi, "items": {str(k): v for k, v in sorted(checkpoint.items())},
                })

            for i in idxs:
                if i not in resolved:
                    raise TransientError("翻译结果不完整，准备重试")
                final[i] = resolved[i]
            done_count += len(idxs)
            now = time.monotonic()
            is_last = bi == len(batches) - 1
            if is_last or now - last_ui >= 0.5:
                last_ui = now
                overall = 0.62 + 0.33 * (done_count / n)
                label = "粤语译为书面语" if cantonese else "翻译"
                self._update(
                    task_id, stage="translate", progress=round(overall, 4),
                    segments_translated=done_count, message=f"{label} · {done_count}/{n} 条",
                )

        result: list[str] = []
        for i in range(n):
            value = clean_line(final[i] or "")
            if not value:
                raise TransientError("翻译结果缺失，准备重试")
            result.append(value)
        return result

    def _cache_get_many(self, keys: list[str]) -> dict[str, str]:
        result: dict[str, str] = {}
        if not keys:
            return result
        unique = list(dict.fromkeys(keys))
        with db.session(self.ctx.db_path) as conn:
            for part in _chunks(unique, 400):
                placeholders = ",".join("?" * len(part))
                rows = conn.execute(
                    f"SELECT cache_key, translated FROM translation_cache WHERE cache_key IN ({placeholders})",
                    part,
                ).fetchall()
                for row in rows:
                    result[row["cache_key"]] = row["translated"]
        return result

    def _cache_put_many(self, items: list[tuple[str, str, str]], settings) -> None:
        if not items:
            return
        now = time.time()
        rows = [
            (key, settings.translator_backend, settings.translator_model.strip(),
             settings.translate_target, source, translated, now)
            for key, source, translated in items
        ]
        with db.session(self.ctx.db_path) as conn:
            conn.executemany(
                "INSERT INTO translation_cache (cache_key, backend, model, target, source, translated, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(cache_key) DO UPDATE SET translated = excluded.translated, created_at = excluded.created_at",
                rows,
            )

    # ----------------------------------------------------------- state updates
    def _update(self, task_id: int, **fields: Any) -> None:
        clean = {k: v for k, v in fields.items() if k in TASK_UPDATE_FIELDS}
        if not clean:
            return
        clean["updated_at"] = time.time()
        assignments = ", ".join(f"{k} = ?" for k in clean)
        with db.session(self.ctx.db_path) as conn:
            conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", (*clean.values(), task_id))

    def _set_media_status(self, video_path: str, status: str, task_id: int) -> None:
        with db.session(self.ctx.db_path) as conn:
            conn.execute(
                "UPDATE media SET status = ? WHERE path = ? AND status != 'has_zh'",
                (status, video_path),
            )

    def _finish_skipped(self, task: dict[str, Any], subtitle_path: str, subtitle_kind: str) -> None:
        """发现已有中文字幕（外挂或内嵌），跳过任务并同步媒体状态。"""
        task_id = int(task["id"])
        now = time.time()
        name = os.path.basename(task["video_path"])
        try:
            self._update(
                task_id, status="canceled", message="已存在中文字幕，已跳过", error="",
                cancel_requested=0, finished_at=now, updated_at=now,
            )
            with db.session(self.ctx.db_path) as conn:
                conn.execute(
                    "UPDATE media SET status = 'has_zh', subtitle_path = ?, subtitle_kind = ?, "
                    "task_id = ?, last_seen = ? WHERE path = ?",
                    (subtitle_path, subtitle_kind, task_id, now, task["video_path"]),
                )
            db.add_event(
                self.ctx.db_path, f"已跳过：{name}（已有中文字幕）", kind="task", task_id=task_id,
            )
        except Exception:  # noqa: BLE001
            log.exception("记录跳过状态失败")

    def _finish_excluded(self, task: dict[str, Any]) -> None:
        """路径被排除规则命中：跳过任务并清理媒体记录。"""
        task_id = int(task["id"])
        now = time.time()
        name = os.path.basename(task["video_path"])
        try:
            self._update(
                task_id, status="canceled", message="路径已排除，已跳过", error="",
                cancel_requested=0, finished_at=now, updated_at=now, next_run_at=0,
            )
            with db.session(self.ctx.db_path) as conn:
                conn.execute("DELETE FROM media WHERE path = ?", (task["video_path"],))
            db.add_event(
                self.ctx.db_path, f"已跳过：{name}（已被排除规则忽略）",
                kind="task", task_id=task_id,
            )
        except Exception:  # noqa: BLE001
            log.exception("记录排除跳过状态失败")

    def _finish_cancelled(self, task: dict[str, Any]) -> None:
        task_id = int(task["id"])
        now = time.time()
        name = os.path.basename(task["video_path"])
        try:
            self._update(
                task_id, status="canceled", message="已取消", cancel_requested=0,
                finished_at=now, next_run_at=0, updated_at=now,
            )
            self._set_media_status(task["video_path"], "missing", task_id)
            db.add_event(self.ctx.db_path, f"已取消：{name}", level="warn", kind="task", task_id=task_id)
        except Exception:  # noqa: BLE001
            log.exception("记录取消状态失败")

    def _release(self, task: dict[str, Any]) -> None:
        """服务停止：退回队列并保留检查点，下次启动继续。"""
        task_id = int(task["id"])
        attempts = max(0, int(task.get("attempts") or 0) - 1)
        try:
            self._update(
                task_id, status="queued", stage="probe", message="服务停止，已排队等待恢复",
                cancel_requested=0, next_run_at=0, attempts=attempts, started_at=None, finished_at=None,
            )
            log.info("任务 #%s 因服务停止退回队列", task_id)
        except Exception:  # noqa: BLE001
            log.exception("退回队列失败")

    def _finish_failed(self, task: dict[str, Any], message: str) -> None:
        task_id = int(task["id"])
        now = time.time()
        name = os.path.basename(task["video_path"])
        try:
            self._update(
                task_id, status="failed", error=message[:1000], message=message[:300],
                finished_at=now, updated_at=now, cancel_requested=0,
            )
            self._set_media_status(task["video_path"], "missing", task_id)
            db.add_event(
                self.ctx.db_path, f"任务失败：{name}（{message}）", level="error", kind="task", task_id=task_id,
            )
        except Exception:  # noqa: BLE001
            log.exception("记录失败状态失败")

    def _handle_retry(self, task: dict[str, Any], settings, message: str) -> None:
        task_id = int(task["id"])
        attempts = int(task.get("attempts") or 0)
        max_attempts = int(settings.task_max_attempts)
        name = os.path.basename(task["video_path"])
        if attempts < max_attempts:
            delay = min(600, 30 * (2 ** max(0, attempts - 1)))
            now = time.time()
            try:
                self._update(
                    task_id, status="queued", next_run_at=now + delay, error=message[:1000],
                    message=f"第 {attempts} 次尝试失败，{delay} 秒后自动重试", finished_at=None,
                    updated_at=now,
                )
                with db.session(self.ctx.db_path) as conn:
                    conn.execute(
                        "UPDATE media SET status = 'tracked' WHERE path = ? AND status != 'has_zh'",
                        (task["video_path"],),
                    )
                db.add_event(
                    self.ctx.db_path, f"任务稍后重试：{name}（{message}）",
                    level="warn", kind="task", task_id=task_id,
                )
                self.ctx.notify_queue()
            except Exception:  # noqa: BLE001
                log.exception("记录重试状态失败")
            return
        self._finish_failed(task, message)
