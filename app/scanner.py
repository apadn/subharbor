"""媒体库扫描：遍历目录、检测中文字幕、增量入队。"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import audio, db, hard_subtitle
from .config import Settings
from .exclusions import ExclusionMatcher, is_excluded
from .languages import find_video_chinese_subtitle

if TYPE_CHECKING:  # pragma: no cover
    from .context import AppContext

log = logging.getLogger("subharbor.scanner")

IGNORED_DIRS = {
    "@eadir", "#recycle", "$recycle.bin", "@recycle", "lost+found",
    "system volume information", ".trashes", ".fseventsd", ".spotlight-v100",
}


def fingerprint_of(size: int, mtime_ns: int) -> str:
    return f"{int(size)}:{int(mtime_ns)}"


def enqueue_task(
    conn,
    video_path: str,
    *,
    media_id: int | None = None,
    root: str = "",
    size: int = 0,
    mtime_ns: int = 0,
    fingerprint: str = "",
    priority: int | None = None,
    force_reset: bool = False,
) -> tuple[int, bool]:
    """把视频放进任务队列。返回 (task_id, 是否新建或重置)。

    同一视频只保留一条任务记录；正在排队/处理中的直接复用；
    已完成且未要求重置的不重复执行。
    """
    now = time.time()
    row = conn.execute("SELECT * FROM tasks WHERE video_path = ?", (video_path,)).fetchone()
    if row is None:
        cur = conn.execute(
            "INSERT INTO tasks (media_id, video_path, root, size, mtime_ns, fingerprint, status, stage, "
            "priority, attempts, progress, message, error, created_at, updated_at, next_run_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'queued', 'probe', ?, 0, 0, '等待处理', '', ?, ?, 0)",
            (media_id, video_path, root, size, mtime_ns, fingerprint, priority or 0, now, now),
        )
        return int(cur.lastrowid), True

    task_id = int(row["id"])
    if row["status"] in ("queued", "running"):
        if media_id is not None:
            conn.execute(
                "UPDATE tasks SET media_id = COALESCE(media_id, ?) WHERE id = ?",
                (media_id, task_id),
            )
        return task_id, False
    if row["status"] == "done" and not force_reset:
        return task_id, False

    conn.execute(
        """
        UPDATE tasks SET
            status = 'queued', stage = 'probe', error = '', message = '等待处理',
            progress = 0, attempts = 0, started_at = NULL, finished_at = NULL,
            cancel_requested = 0, next_run_at = 0,
            media_id = COALESCE(?, media_id), root = ?, size = ?, mtime_ns = ?, fingerprint = ?,
            priority = COALESCE(?, priority),
            source_language = '', output_path = '', work_dir = '', engine = '',
            duration_seconds = 0, chunk_total = 0, chunks_done = 0,
            segment_total = 0, segments_translated = 0, updated_at = ?
        WHERE id = ?
        """,
        (
            media_id, root, size, mtime_ns, fingerprint, priority,
            now, task_id,
        ),
    )
    return task_id, True


def is_within_roots(path: str, roots: list[str]) -> bool:
    norm = os.path.normpath(path)
    for root in roots:
        base = os.path.normpath(root)
        try:
            if os.path.commonpath([norm, base]) == base:
                return True
        except ValueError:
            continue
    return False


class LibraryScanner:
    """单例扫描器。同一时刻只允许一次扫描。"""

    def __init__(self, ctx: "AppContext"):
        self.ctx = ctx
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        return self._lock.locked()

    # ------------------------------------------------------------------ scan
    def scan(self, trigger: str = "manual", root: str | None = None) -> dict[str, Any]:
        if not self._lock.acquire(blocking=False):
            return {"ok": True, "busy": True, "message": "扫描正在进行中"}
        try:
            return self._scan_locked(trigger, root)
        finally:
            self._lock.release()

    def _scan_locked(self, trigger: str, root: str | None) -> dict[str, Any]:
        ctx = self.ctx
        settings = ctx.settings.load()
        started = time.time()
        run_id = self._begin_run(trigger, root or "")
        counts = {
            "roots": 0, "videos_found": 0, "new": 0, "changed": 0,
            "has_subtitle": 0, "queued": 0, "ignored": 0, "removed": 0, "excluded": 0,
        }
        errors: list[str] = []
        seen: set[str] = set()
        scanned_roots: list[str] = []

        target_roots: list[str]
        if root:
            requested = os.path.normpath(root)
            if not is_within_roots(requested, settings.media_roots):
                return self._fail_run(run_id, "扫描目录不在媒体库配置中")
            target_roots = [requested]
        else:
            target_roots = list(settings.media_roots)
        if not target_roots:
            return self._fail_run(run_id, "尚未配置媒体目录")

        run_started = time.time()
        matcher = ExclusionMatcher(settings.exclude_patterns, settings.media_roots)
        excluded_running = 0
        try:
            with db.session(ctx.db_path) as conn:
                excluded_count, excluded_running = self._purge_excluded(conn, settings, matcher)
                counts["excluded"] = excluded_count
                for root_path in target_roots:
                    if not os.path.isdir(root_path):
                        errors.append(f"目录不存在：{root_path}")
                        continue
                    scanned_roots.append(root_path)
                    counts["roots"] += 1
                    self._walk_root(conn, root_path, settings, counts, seen, errors, matcher)

                if root is None:
                    self._cleanup_stale(conn, settings, counts, seen, scanned_roots, run_started)

            finished = time.time()
            duration = round(finished - started, 2)
            summary = {
                "ok": True, "busy": False, "run_id": run_id, "trigger": trigger,
                "root": root or "", "status": "done" if not errors else "done_with_errors",
                "started_at": started, "finished_at": finished, "duration_seconds": duration,
                "errors": errors, **counts,
            }
            with db.session(ctx.db_path) as conn:
                conn.execute(
                    "UPDATE scan_runs SET status = ?, finished_at = ?, roots = ?, videos_found = ?, "
                    "new_count = ?, changed_count = ?, has_subtitle = ?, queued = ?, ignored = ?, "
                    "removed = ?, error = ? WHERE id = ?",
                    (
                        "done" if not errors else "done_with_errors", finished,
                        counts["roots"], counts["videos_found"], counts["new"], counts["changed"],
                        counts["has_subtitle"], counts["queued"], counts["ignored"], counts["removed"],
                        "; ".join(errors)[:500], run_id,
                    ),
                )
            message = (
                f"扫描完成：发现 {counts['videos_found']} 个视频，新增 {counts['new']}，"
                f"入队 {counts['queued']}，已有中文字幕 {counts['has_subtitle']}"
            )
            if counts["excluded"]:
                message += f"，排除规则清理 {counts['excluded']} 个"
            if excluded_running:
                message += f"，取消 {excluded_running} 个处理中任务"
            if errors:
                message += f"，{len(errors)} 个目录异常"
            db.add_event(ctx.db_path, message, level="warn" if errors else "info", kind="scan")
            log.info(message)
            if counts["queued"]:
                ctx.notify_queue()
            return summary
        except Exception as exc:  # noqa: BLE001
            log.exception("扫描失败")
            self._finish_run_error(run_id, str(exc))
            return {
                "ok": False, "busy": False, "run_id": run_id, "trigger": trigger,
                "status": "failed", "started_at": started, "finished_at": time.time(),
                "errors": errors + [f"扫描异常：{exc}"], **counts,
            }

    # ------------------------------------------------------------- internals
    def _begin_run(self, trigger: str, root: str) -> int:
        with db.session(self.ctx.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO scan_runs (trigger, status, root, started_at) VALUES (?, 'running', ?, ?)",
                (trigger, root, time.time()),
            )
            return int(cur.lastrowid)

    def _fail_run(self, run_id: int, message: str) -> dict[str, Any]:
        now = time.time()
        self._finish_run_error(run_id, message)
        return {"ok": False, "busy": False, "run_id": run_id, "status": "failed", "error": message,
                "errors": [message], "finished_at": now}

    def _finish_run_error(self, run_id: int, message: str) -> None:
        try:
            with db.session(self.ctx.db_path) as conn:
                conn.execute(
                    "UPDATE scan_runs SET status = 'failed', finished_at = ?, error = ? WHERE id = ?",
                    (time.time(), message[:500], run_id),
                )
            db.add_event(self.ctx.db_path, f"扫描失败：{message}", level="error", kind="scan")
        except Exception:  # noqa: BLE001
            log.exception("记录扫描失败状态时出错")

    def _walk_root(
        self,
        conn,
        root: str,
        settings: Settings,
        counts: dict[str, int],
        seen: set[str],
        errors: list[str],
        matcher: ExclusionMatcher | None = None,
    ) -> None:
        min_bytes = settings.min_file_size_mb * 1024 * 1024
        video_exts = set(settings.video_extensions)
        matcher = matcher or ExclusionMatcher(settings.exclude_patterns, settings.media_roots)
        if matcher.matches(root):
            return

        def on_error(exc: OSError) -> None:
            errors.append(f"无法读取目录 {exc.filename}：{exc.strerror}")

        for dirpath, dirnames, filenames in os.walk(root, onerror=on_error, followlinks=False):
            dirnames[:] = sorted(
                d for d in dirnames
                if not d.startswith(".") and d.lower() not in IGNORED_DIRS
                and not matcher.matches(os.path.join(dirpath, d))
            )
            videos = []
            for name in sorted(filenames):
                if name.startswith("."):
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext not in video_exts:
                    continue
                if matcher.matches(os.path.join(dirpath, name)):
                    continue
                videos.append(name)
            if not videos:
                continue
            for name in videos:
                full = os.path.join(dirpath, name)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                if not os.path.isfile(full) or st.st_size < min_bytes:
                    continue
                norm = os.path.normpath(full)
                seen.add(norm)
                counts["videos_found"] += 1
                stem = os.path.splitext(name)[0]
                fp = fingerprint_of(st.st_size, st.st_mtime_ns)
                zh = find_video_chinese_subtitle(full, settings)
                probe_fp = ""
                if zh is None:
                    probe_row = conn.execute(
                        "SELECT status, subtitle_kind, fingerprint, embedded_probe, hard_probe "
                        "FROM media WHERE path = ?",
                        (norm,),
                    ).fetchone()
                    if probe_row is not None and probe_row["fingerprint"] == fp:
                        probe_fp = fp
                        if probe_row["embedded_probe"] == fp:
                            if probe_row["status"] == "has_zh" and probe_row["subtitle_kind"] == "embedded":
                                zh = ("", "embedded")
                        elif audio.has_embedded_chinese_subtitle(full):
                            zh = ("", "embedded")
                        if zh is None and hard_subtitle.cached_probe_result(probe_row["hard_probe"], fp):
                            zh = ("", "hard")
                    else:
                        if audio.has_embedded_chinese_subtitle(full):
                            zh = ("", "embedded")
                        probe_fp = fp
                try:
                    self._process_video(
                        conn, norm, stem, st, zh, root, settings, counts, probe_fp=probe_fp
                    )
                except Exception as exc:  # noqa: BLE001
                    log.exception("处理媒体记录失败：%s", full)
                    errors.append(f"处理 {name} 失败：{exc}")
            conn.commit()

    def _process_video(
        self,
        conn,
        path: str,
        stem: str,
        st: os.stat_result,
        zh: tuple[str, str] | None,
        root: str,
        settings: Settings,
        counts: dict[str, int],
        probe_fp: str = "",
    ) -> None:
        now = time.time()
        fp = fingerprint_of(st.st_size, st.st_mtime_ns)
        row = conn.execute("SELECT * FROM media WHERE path = ?", (path,)).fetchone()
        task = conn.execute(
            "SELECT id, status FROM tasks WHERE video_path = ?", (path,)
        ).fetchone()
        zh_path, zh_kind = zh if zh else ("", "")

        if row is None:
            counts["new"] += 1
            status = "has_zh" if zh else "missing"
            cur = conn.execute(
                "INSERT INTO media (path, root, rel_path, dir, stem, ext, size, mtime_ns, fingerprint, "
                "status, subtitle_path, subtitle_kind, embedded_probe, first_seen, last_seen) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    path, root, os.path.relpath(path, root), os.path.dirname(path), stem,
                    os.path.splitext(path)[1].lower(), st.st_size, st.st_mtime_ns, fp,
                    status, zh_path, zh_kind, probe_fp, now, now,
                ),
            )
            media_id = int(cur.lastrowid)
            if zh:
                counts["has_subtitle"] += 1
            elif task is not None:
                conn.execute(
                    "UPDATE media SET status = ?, task_id = ? WHERE id = ?",
                    ("tracked" if task["status"] in ("queued", "running") else "missing", task["id"], media_id),
                )
            elif settings.auto_generate:
                task_id, created = enqueue_task(
                    conn, path, media_id=media_id, root=root,
                    size=st.st_size, mtime_ns=st.st_mtime_ns, fingerprint=fp,
                )
                if created:
                    counts["queued"] += 1
                conn.execute(
                    "UPDATE media SET status = ?, task_id = ? WHERE id = ?",
                    ("tracked" if created else "missing", task_id, media_id),
                )
            return

        media_id = int(row["id"])
        changed = row["fingerprint"] != fp

        if row["status"] == "ignored" and not changed:
            conn.execute(
                "UPDATE media SET last_seen = ?, embedded_probe = ? WHERE id = ?",
                (now, probe_fp or row["embedded_probe"], media_id),
            )
            counts["ignored"] += 1
            return

        if changed:
            counts["changed"] += 1
            conn.execute(
                "UPDATE media SET root = ?, rel_path = ?, dir = ?, stem = ?, ext = ?, size = ?, "
                "mtime_ns = ?, fingerprint = ?, embedded_probe = ?, hard_probe = '', last_seen = ? WHERE id = ?",
                (
                    root, os.path.relpath(path, root), os.path.dirname(path), stem,
                    os.path.splitext(path)[1].lower(), st.st_size, st.st_mtime_ns, fp,
                    probe_fp, now, media_id,
                ),
            )
            if zh:
                counts["has_subtitle"] += 1
                self._cancel_queued(conn, task, now)
                conn.execute(
                    "UPDATE media SET status = 'has_zh', subtitle_path = ?, subtitle_kind = ?, task_id = ? "
                    "WHERE id = ?",
                    (zh_path, zh_kind, task["id"] if task else None, media_id),
                )
                return
            if task is not None and task["status"] in ("queued", "running"):
                conn.execute(
                    "UPDATE media SET status = 'tracked', subtitle_path = '', subtitle_kind = '' WHERE id = ?",
                    (media_id,),
                )
            elif settings.auto_generate:
                task_id, created = enqueue_task(
                    conn, path, media_id=media_id, root=root,
                    size=st.st_size, mtime_ns=st.st_mtime_ns, fingerprint=fp, force_reset=True,
                )
                if created:
                    counts["queued"] += 1
                conn.execute(
                    "UPDATE media SET status = ?, subtitle_path = '', subtitle_kind = '', task_id = ? WHERE id = ?",
                    ("tracked" if created else "missing", task_id, media_id),
                )
            else:
                conn.execute(
                    "UPDATE media SET status = 'missing', subtitle_path = '', subtitle_kind = '', "
                    "task_id = ? WHERE id = ?",
                    (task["id"] if task else None, media_id),
                )
            return

        # ---- 文件未变化 ----
        if zh:
            counts["has_subtitle"] += 1
            self._cancel_queued(conn, task, now)
            conn.execute(
                "UPDATE media SET status = 'has_zh', subtitle_path = ?, subtitle_kind = ?, "
                "embedded_probe = ?, last_seen = ? WHERE id = ?",
                (zh_path, zh_kind, probe_fp, now, media_id),
            )
            return

        # 当前没有中文字幕
        task_active = task is not None and task["status"] in ("queued", "running")

        def mark(status: str, task_id: int | None) -> None:
            conn.execute(
                "UPDATE media SET status = ?, subtitle_path = '', subtitle_kind = '', "
                "embedded_probe = ?, task_id = ?, last_seen = ? WHERE id = ?",
                (status, probe_fp, task_id, now, media_id),
            )

        if task_active:
            mark("tracked", int(task["id"]))
            return

        if task is not None and task["status"] == "done":
            # 已完成任务对应的字幕文件被外部删除（或未落盘）→ 重新生成
            if settings.auto_generate:
                task_id, created = enqueue_task(
                    conn, path, media_id=media_id, root=root,
                    size=st.st_size, mtime_ns=st.st_mtime_ns, fingerprint=fp, force_reset=True,
                )
                if created:
                    counts["queued"] += 1
                mark("tracked" if created else "missing", task_id)
            else:
                mark("missing", int(task["id"]))
            return

        if task is None and settings.auto_generate:
            task_id, created = enqueue_task(
                conn, path, media_id=media_id, root=root,
                size=st.st_size, mtime_ns=st.st_mtime_ns, fingerprint=fp,
            )
            if created:
                counts["queued"] += 1
            mark("tracked" if created else "missing", task_id)
            return

        mark("missing", int(task["id"]) if task else None)

    def _cleanup_stale(
        self,
        conn,
        settings: Settings,
        counts: dict[str, int],
        seen: set[str],
        scanned_roots: list[str],
        run_started: float,
    ) -> None:
        now = time.time()
        # 已消失文件对应的排队任务先取消，避免它们继续占用队列
        if scanned_roots:
            pending = conn.execute(
                "SELECT id, video_path FROM tasks WHERE status = 'queued'"
            ).fetchall()
            for row in pending:
                path = row["video_path"]
                if path in seen or os.path.exists(path) or not is_within_roots(path, scanned_roots):
                    continue
                conn.execute(
                    "UPDATE tasks SET status = 'canceled', message = '源文件已不存在', finished_at = ?, "
                    "updated_at = ? WHERE id = ? AND status = 'queued'",
                    (now, now, row["id"]),
                )

        rows = conn.execute(
            "SELECT id, path FROM media WHERE last_seen < ?", (run_started,)
        ).fetchall()
        for row in rows:
            if row["path"] in seen:
                continue
            running = conn.execute(
                "SELECT 1 FROM tasks WHERE video_path = ? AND status = 'running'",
                (row["path"],),
            ).fetchone()
            if running:
                continue
            conn.execute("DELETE FROM media WHERE id = ?", (row["id"],))
            counts["removed"] += 1

    # ------------------------------------------------------- exclusion rules
    @staticmethod
    def _purge_excluded(
        conn, settings: Settings, matcher: ExclusionMatcher | None = None
    ) -> tuple[int, int]:
        """移除命中排除规则的媒体与任务记录，运行中任务请求取消。"""
        matcher = matcher or ExclusionMatcher(settings.exclude_patterns, settings.media_roots)
        if not matcher:
            return 0, 0
        now = time.time()
        affected: set[str] = set()
        running = 0
        for row in conn.execute("SELECT id, video_path, status FROM tasks").fetchall():
            path = row["video_path"]
            if not matcher.matches(path):
                continue
            affected.add(path)
            if row["status"] == "running":
                conn.execute(
                    "UPDATE tasks SET cancel_requested = 1, message = '路径已排除，正在取消', "
                    "updated_at = ? WHERE id = ? AND status = 'running'",
                    (now, row["id"]),
                )
                running += 1
            else:
                conn.execute("DELETE FROM tasks WHERE id = ?", (row["id"],))
        for row in conn.execute("SELECT id, path FROM media").fetchall():
            if matcher.matches(row["path"]):
                affected.add(row["path"])
                conn.execute("DELETE FROM media WHERE id = ?", (row["id"],))
        return len(affected), running

    def apply_exclusions(self) -> dict[str, Any]:
        """让当前排除规则立即生效（取消排队/处理中任务并清理媒体记录）。"""
        settings = self.ctx.settings.load()
        matcher = ExclusionMatcher(settings.exclude_patterns, settings.media_roots)
        if not matcher:
            return {"ok": True, "removed": 0, "running": 0}
        with db.session(self.ctx.db_path) as conn:
            removed, running = self._purge_excluded(conn, settings, matcher)
        if removed or running:
            parts = []
            if removed:
                parts.append(f"清理 {removed} 个视频记录")
            if running:
                parts.append(f"取消 {running} 个处理中任务")
            db.add_event(
                self.ctx.db_path, "排除规则生效：" + "，".join(parts),
                level="warn" if running else "info", kind="scan",
            )
            self.ctx.notify_queue()
        return {"ok": True, "removed": removed, "running": running}

    # ------------------------------------------------------- single add / enqueue
    def inspect_video(self, video_path: str) -> dict[str, Any]:
        """检查单个视频路径是否可入队，返回错误原因或基本信息。"""
        settings = self.ctx.settings.load()
        norm = os.path.normpath(os.path.abspath(video_path))
        if not os.path.isfile(norm):
            return {"ok": False, "code": "not_found", "error": "视频文件不存在"}
        root = self._match_root(norm, settings.media_roots)
        if root is None:
            return {"ok": False, "code": "outside_roots", "error": "文件不在已配置的媒体目录内"}
        if is_excluded(norm, settings.exclude_patterns, settings.media_roots):
            return {"ok": False, "code": "excluded", "error": "该路径已被排除规则忽略"}
        ext = os.path.splitext(norm)[1].lower()
        if ext not in settings.video_extensions:
            return {"ok": False, "code": "bad_extension", "error": f"不支持的视频扩展名：{ext}"}
        st = os.stat(norm)
        if st.st_size < settings.min_file_size_mb * 1024 * 1024:
            return {"ok": False, "code": "too_small", "error": "文件小于最小处理大小"}
        zh = find_video_chinese_subtitle(norm, settings)
        if zh is None and audio.has_embedded_chinese_subtitle(norm):
            zh = ("", "embedded")
        if zh is not None:
            return {
                "ok": False, "code": "subtitle_exists",
                "error": "该视频已内嵌中文字幕" if zh[1] == "embedded" else "该视频已存在中文字幕",
                "subtitle_path": zh[0], "subtitle_kind": zh[1],
            }
        return {
            "ok": True, "path": norm, "root": root, "size": st.st_size,
            "mtime_ns": st.st_mtime_ns, "fingerprint": fingerprint_of(st.st_size, st.st_mtime_ns),
        }

    @staticmethod
    def _cancel_queued(conn, task, now: float) -> None:
        """检测到中文字幕后，取消排队任务并通知运行中的任务停止。"""
        if task is None:
            return
        if task["status"] == "queued":
            conn.execute(
                "UPDATE tasks SET status = 'canceled', message = '已存在中文字幕，已取消', finished_at = ?, "
                "updated_at = ?, next_run_at = 0 WHERE id = ? AND status = 'queued'",
                (now, now, task["id"]),
            )
        elif task["status"] == "running":
            conn.execute(
                "UPDATE tasks SET cancel_requested = 1, message = '检测到中文字幕，正在取消', updated_at = ? "
                "WHERE id = ? AND status = 'running'",
                (now, task["id"]),
            )

    @staticmethod
    def _match_root(path: str, roots: list[str]) -> str | None:
        for root in roots:
            base = os.path.normpath(root)
            try:
                if os.path.commonpath([path, base]) == base:
                    return base
            except ValueError:
                continue
        return None

    def ensure_media_for_video(
        self, conn, info: dict[str, Any], settings: Settings
    ) -> tuple[int, str]:
        """确保 media 行存在，返回 (media_id, 之前的状态)。"""
        path = info["path"]
        row = conn.execute("SELECT * FROM media WHERE path = ?", (path,)).fetchone()
        now = time.time()
        if row is None:
            cur = conn.execute(
                "INSERT INTO media (path, root, rel_path, dir, stem, ext, size, mtime_ns, fingerprint, "
                "status, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'missing', ?, ?)",
                (
                    path, info["root"], os.path.relpath(path, info["root"]), os.path.dirname(path),
                    os.path.splitext(os.path.basename(path))[0],
                    os.path.splitext(path)[1].lower(), info["size"], info["mtime_ns"],
                    info["fingerprint"], now, now,
                ),
            )
            return int(cur.lastrowid), "new"
        return int(row["id"]), row["status"]

    def add_video(self, video_path: str, priority: int = 0) -> dict[str, Any]:
        """手动把单个视频加入队列（强制重置已有任务，保留断点文件）。"""
        settings = self.ctx.settings.load()
        info = self.inspect_video(video_path)
        if not info["ok"]:
            return info
        with db.session(self.ctx.db_path) as conn:
            media_id, _old = self.ensure_media_for_video(conn, info, settings)
            task_id, created = enqueue_task(
                conn, info["path"], media_id=media_id, root=info["root"],
                size=info["size"], mtime_ns=info["mtime_ns"], fingerprint=info["fingerprint"],
                priority=priority, force_reset=True,
            )
            conn.execute(
                "UPDATE media SET status = 'tracked', task_id = ?, subtitle_path = '', subtitle_kind = '' "
                "WHERE id = ?",
                (task_id, media_id),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if created:
            name = os.path.basename(info["path"])
            db.add_event(self.ctx.db_path, f"加入队列：{name}", kind="queue", task_id=task_id)
            self.ctx.notify_queue()
        return {"ok": True, "created": created, "task": dict(row)}

    def enqueue_media(self, media_id: int, priority: int | None = None) -> dict[str, Any]:
        """把媒体库中的某条记录重新加入队列。"""
        with db.session(self.ctx.db_path) as conn:
            row = conn.execute("SELECT * FROM media WHERE id = ?", (media_id,)).fetchone()
        if row is None:
            return {"ok": False, "code": "not_found", "error": "媒体记录不存在"}
        if row["status"] == "has_zh":
            return {"ok": False, "code": "subtitle_exists", "error": "该视频已有中文字幕"}
        active = self._active_task_for(row["path"])
        if active is not None:
            return {"ok": False, "code": "active", "error": "该视频已在队列中", "task_id": active}
        return self.add_video(row["path"], priority=priority or 0)

    def _active_task_for(self, path: str) -> int | None:
        with db.session(self.ctx.db_path) as conn:
            row = conn.execute(
                "SELECT id FROM tasks WHERE video_path = ? AND status IN ('queued', 'running')",
                (path,),
            ).fetchone()
        return int(row["id"]) if row else None

    def ignore_media(self, media_id: int) -> dict[str, Any]:
        with db.session(self.ctx.db_path) as conn:
            row = conn.execute("SELECT * FROM media WHERE id = ?", (media_id,)).fetchone()
            if row is None:
                return {"ok": False, "code": "not_found", "error": "媒体记录不存在"}
            task = conn.execute(
                "SELECT id, status FROM tasks WHERE video_path = ?", (row["path"],)
            ).fetchone()
            if task is not None and task["status"] == "running":
                return {"ok": False, "code": "active", "error": "任务正在处理中，请先取消"}
            if task is not None and task["status"] == "queued":
                conn.execute(
                    "UPDATE tasks SET status = 'canceled', message = '已忽略', finished_at = ?, "
                    "updated_at = ?, cancel_requested = 0 WHERE id = ? AND status = 'queued'",
                    (time.time(), time.time(), task["id"]),
                )
            conn.execute("UPDATE media SET status = 'ignored' WHERE id = ?", (media_id,))
        return {"ok": True}


def list_scans(db_path: str, limit: int = 10) -> list[dict[str, Any]]:
    with db.session(db_path) as conn:
        rows = conn.execute("SELECT * FROM scan_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def path_under(path: str, roots: list[str]) -> bool:
    norm = os.path.normpath(os.path.abspath(path))
    for root in roots:
        base = os.path.normpath(os.path.abspath(root))
        try:
            if os.path.commonpath([norm, base]) == base:
                return True
        except ValueError:
            continue
    return False


__all__ = [
    "LibraryScanner", "enqueue_task", "fingerprint_of", "is_within_roots",
    "list_scans", "path_under", "Path",
]
