"""应用上下文：把数据库、设置、队列、扫描器装在一起，便于测试时隔离。"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from .config import SettingsStore, ffmpeg_bin

if TYPE_CHECKING:  # pragma: no cover
    from .queue import QueueManager
    from .scanner import LibraryScanner


@dataclass
class AppContext:
    data_dir: Path
    db_path: Path
    work_dir: Path
    settings: SettingsStore
    started_at: float = field(default_factory=time.time)
    queue: "QueueManager | None" = None
    scanner: "LibraryScanner | None" = None
    _ffmpeg_cache: dict | None = None
    _keeper: object | None = None

    def open_keeper(self) -> None:
        """保持一个常驻连接，避免 WAL 文件在并发短连接之间被反复删除重建。"""
        if self._keeper is None:
            from .db import connect
            conn = connect(str(self.db_path))
            conn.execute("SELECT 1").fetchone()
            self._keeper = conn

    def close_keeper(self) -> None:
        if self._keeper is not None:
            try:
                self._keeper.close()  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass
            self._keeper = None

    def notify_queue(self) -> None:
        if self.queue is not None:
            self.queue.notify()

    def ffmpeg_info(self) -> dict:
        if self._ffmpeg_cache is not None:
            return self._ffmpeg_cache
        info = {"available": False, "version": "", "path": ffmpeg_bin()}
        try:
            kwargs: dict = {}
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            cp = subprocess.run(
                [ffmpeg_bin(), "-version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=10,
                **kwargs,
            )
            text = cp.stdout.decode("utf-8", errors="replace").strip().splitlines()
            if cp.returncode == 0 and text:
                info["available"] = True
                info["version"] = text[0][:160]
        except (OSError, subprocess.SubprocessError):
            pass
        self._ffmpeg_cache = info
        return info
