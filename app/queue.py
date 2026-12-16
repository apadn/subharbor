"""任务队列：认领、并发控制、暂停/恢复、取消、重启恢复。"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import TYPE_CHECKING, Any

from . import db
from .pipeline import SubtitlePipeline

if TYPE_CHECKING:  # pragma: no cover
    from .context import AppContext

log = logging.getLogger("subharbor.queue")

ACTIVE_STATUSES = ("queued", "running")


class QueueManager:
    def __init__(self, ctx: "AppContext"):
        self.ctx = ctx
        self._workers: dict[int, asyncio.Task] = {}
        self._wake: asyncio.Event | None = None
        self._loop_task: asyncio.Task | None = None
        self._event_loop: asyncio.AbstractEventLoop | None = None
        self._stop_event = threading.Event()
        self._pipeline = SubtitlePipeline(ctx)
        self.stopping = False
        self._paused = self._read_paused()
        if self._paused:
            log.warning("队列处于暂停状态（上次运行时暂停）")

    # ------------------------------------------------------------------ state
    def _read_paused(self) -> bool:
        try:
            with db.session(self.ctx.db_path) as conn:
                row = conn.execute("SELECT value FROM kv WHERE key = 'queue_paused'").fetchone()
            return bool(row and row["value"] == "1")
        except Exception:  # noqa: BLE001
            return False

    @property
    def paused(self) -> bool:
        return self._paused

    def pause(self) -> None:
        self._paused = True
        with db.session(self.ctx.db_path) as conn:
            conn.execute(
                "INSERT INTO kv (key, value) VALUES ('queue_paused', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )
        db.add_event(self.ctx.db_path, "队列已暂停，新任务不再开始", kind="queue")

    def resume(self) -> None:
        self._paused = False
        with db.session(self.ctx.db_path) as conn:
            conn.execute(
                "INSERT INTO kv (key, value) VALUES ('queue_paused', '0') "
                "ON CONFLICT(key) DO UPDATE SET value = '0'"
            )
        db.add_event(self.ctx.db_path, "队列已恢复", kind="queue")
        self.notify()

    def notify(self) -> None:
        loop = self._event_loop
        wake = self._wake
        if wake is None or loop is None:
            return
        try:
            loop.call_soon_threadsafe(wake.set)
        except RuntimeError:
            pass

    # --------------------------------------------------------------- lifecycle
    def _recover(self) -> int:
        now = time.time()
        with db.session(self.ctx.db_path) as conn:
            rows = conn.execute("SELECT id FROM tasks WHERE status = 'running'").fetchall()
            if not rows:
                return 0
            conn.execute(
                "UPDATE tasks SET status = 'queued', stage = 'probe', message = '服务重启，已重新排队', "
                "attempts = CASE WHEN attempts > 0 THEN attempts - 1 ELSE 0 END, started_at = NULL, "
                "cancel_requested = 0, next_run_at = 0, updated_at = ? WHERE status = 'running'",
                (now,),
            )
        if rows:
            db.add_event(
                self.ctx.db_path, f"服务重启，恢复 {len(rows)} 个未完成任务（从断点继续）", kind="queue",
            )
        return len(rows)

    async def start(self) -> None:
        self._event_loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        self.stopping = False
        recovered = self._recover()
        if recovered:
            log.info("恢复 %s 个未完成任务", recovered)
        self._loop_task = asyncio.create_task(self._loop(), name="queue-dispatcher")
        self._wake.set()

    async def stop(self) -> None:
        self.stopping = True
        self._stop_event.set()
        if self._wake is not None:
            self._wake.set()
        if self._loop_task is not None:
            self._loop_task.cancel()
            await asyncio.gather(self._loop_task, return_exceptions=True)
            self._loop_task = None
        workers = list(self._workers.values())
        if workers:
            _done, pending = await asyncio.wait(workers, timeout=10)
            if pending:
                log.warning("%s 个任务未在退出前完成，将在下次启动后从断点恢复", len(pending))
        self._workers.clear()

    # ------------------------------------------------------------------ worker
    async def _loop(self) -> None:
        assert self._wake is not None
        while not self.stopping:
            try:
                self._reap()
                if not self._paused:
                    limit = max(1, min(4, int(self.ctx.settings.load().max_concurrent_tasks)))
                    while len(self._workers) < limit and not self.stopping:
                        task = self._claim_next()
                        if task is None:
                            break
                        worker = asyncio.create_task(self._run_task(task), name=f"task-{task['id']}")
                        self._workers[int(task["id"])] = worker
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("队列调度异常")
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=0.5)
            except asyncio.TimeoutError:
                continue

    def _reap(self) -> None:
        for task_id, worker in list(self._workers.items()):
            if worker.done():
                self._workers.pop(task_id, None)
                if not worker.cancelled():
                    try:
                        worker.exception()
                    except Exception:  # noqa: BLE001
                        pass

    def _claim_next(self) -> dict[str, Any] | None:
        now = time.time()
        with db.session(self.ctx.db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT id FROM tasks WHERE status = 'queued' AND next_run_at <= ? "
                "ORDER BY priority DESC, id ASC LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return None
            cur = conn.execute(
                "UPDATE tasks SET status = 'running', stage = 'probe', message = '准备中', error = '', "
                "started_at = ?, updated_at = ?, finished_at = NULL, cancel_requested = 0, "
                "next_run_at = 0, attempts = attempts + 1 WHERE id = ? AND status = 'queued'",
                (now, now, row["id"]),
            )
            if cur.rowcount != 1:
                return None
            claimed = conn.execute("SELECT * FROM tasks WHERE id = ?", (row["id"],)).fetchone()
            return dict(claimed) if claimed is not None else None

    async def _run_task(self, task: dict[str, Any]) -> None:
        task_id = int(task["id"])
        try:
            await asyncio.to_thread(self._pipeline.run, task, self._stop_event)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("任务 #%s 执行线程异常", task_id)
            try:
                with db.session(self.ctx.db_path) as conn:
                    conn.execute(
                        "UPDATE tasks SET status = 'queued', message = '任务线程异常，已重新排队', updated_at = ? "
                        "WHERE id = ? AND status = 'running'",
                        (time.time(), task_id),
                    )
            except Exception:  # noqa: BLE001
                log.exception("重置异常任务状态失败")
        finally:
            if self._wake is not None:
                try:
                    self._wake.set()
                except RuntimeError:
                    pass

    # ------------------------------------------------------------------ cancel
    def cancel(self, task_id: int) -> dict[str, Any]:
        now = time.time()
        canceled_inline = False
        event_message = ""
        with db.session(self.ctx.db_path) as conn:
            row = conn.execute(
                "SELECT id, status, video_path FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                return {"ok": False, "code": "not_found", "error": "任务不存在"}
            if row["status"] == "queued":
                cur = conn.execute(
                    "UPDATE tasks SET status = 'canceled', message = '已取消', finished_at = ?, "
                    "updated_at = ?, cancel_requested = 0, next_run_at = 0 WHERE id = ? AND status = 'queued'",
                    (now, now, task_id),
                )
                if cur.rowcount == 1:
                    conn.execute(
                        "UPDATE media SET status = 'missing' WHERE path = ? AND status != 'has_zh'",
                        (row["video_path"],),
                    )
                    canceled_inline = True
                    event_message = f"已取消：{row['video_path'].replace(chr(92), '/').rsplit('/', 1)[-1]}"
            elif row["status"] == "running":
                conn.execute(
                    "UPDATE tasks SET cancel_requested = 1, message = '正在取消…', updated_at = ? WHERE id = ?",
                    (now, task_id),
                )
                return {"ok": True, "status": "cancelling"}
            else:
                return {"ok": False, "code": "not_active", "error": "任务已结束，无需取消", "status": row["status"]}
        if canceled_inline:
            db.add_event(self.ctx.db_path, event_message, level="warn", kind="task", task_id=task_id)
            return {"ok": True, "status": "canceled"}
        return {"ok": False, "code": "not_active", "error": "任务已结束，无需取消"}
