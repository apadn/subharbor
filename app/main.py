"""FastAPI 入口：REST API、静态前端托管、后台调度器与生命周期。"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import platform
import shutil
import socket
import sys
import time
from pathlib import Path
from typing import Any

import psutil
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import auth, db
from .config import (
    APP_NAME, VERSION, WHISPER_COMPUTE_TYPES, WHISPER_LANGUAGES, SettingsStore,
    data_dir_from_env, resolved_model_dir,
)
from .context import AppContext
from .exclusions import is_excluded
from .engines import (
    build_translator, check_translator, clear_model_cache, list_translator_models,
    prepare_whisper, whisper_status,
)
from .engines.base import TranslatorError
from .engines.whisper import MODEL_LABELS
from .queue import QueueManager
from .scanner import LibraryScanner, list_scans
from .schemas import (
    ClearTasksRequest, LoginRequest, PasswordChangeRequest, PriorityRequest,
    RegisterRequest, ScanRequest, TaskCreateRequest, TestTranslateRequest,
    TranslatorModelsRequest,
)

log = logging.getLogger("subharbor")

STATIC_DIR = Path(__file__).resolve().parent / "static"
TASK_STATUSES = ("queued", "running", "done", "failed", "canceled")


# --------------------------------------------------------------------------- helpers
def build_context(data_dir: str | os.PathLike, environ: dict[str, str] | None = None) -> AppContext:
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    db_path = directory / "subharbor.db"
    work_dir = directory / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    db.init_db(str(db_path))
    store = SettingsStore(str(db_path), environ=environ)
    return AppContext(data_dir=directory, db_path=db_path, work_dir=work_dir, settings=store)


def _task_out(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["video_name"] = os.path.basename(data["video_path"])
    data["dir"] = os.path.dirname(data["video_path"])
    return data


def _media_out(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["name"] = os.path.basename(data["path"])
    data["dir"] = os.path.dirname(data["path"])
    return data


def _task_counts(conn) -> dict[str, int]:
    counts = {"all": 0, "queued": 0, "running": 0, "done": 0, "failed": 0, "canceled": 0}
    for row in conn.execute("SELECT status, COUNT(*) AS c FROM tasks GROUP BY status"):
        if row["status"] in counts:
            counts[row["status"]] = int(row["c"])
            counts["all"] += int(row["c"])
    return counts


def _library_counts(conn) -> dict[str, Any]:
    lib: dict[str, Any] = {"total": 0, "has_zh": 0, "missing": 0, "tracked": 0, "ignored": 0}
    for row in conn.execute("SELECT status, COUNT(*) AS c FROM media GROUP BY status"):
        if row["status"] in lib:
            lib[row["status"]] = int(row["c"])
        lib["total"] += int(row["c"])
    denom = lib["total"] - lib["ignored"]
    lib["coverage"] = round(lib["has_zh"] / denom, 4) if denom > 0 else 0.0
    return lib


def _media_counts(conn) -> dict[str, int]:
    counts = {"all": 0, "missing": 0, "tracked": 0, "has_zh": 0, "ignored": 0}
    for row in conn.execute("SELECT status, COUNT(*) AS c FROM media GROUP BY status"):
        if row["status"] in counts:
            counts[row["status"]] = int(row["c"])
        counts["all"] += int(row["c"])
    return counts


def _system_brief(ctx: AppContext) -> dict[str, Any]:
    vm = psutil.virtual_memory()
    try:
        load = [round(float(x), 2) for x in psutil.getloadavg()]
    except (OSError, AttributeError):
        load = [0.0, 0.0, 0.0]
    disk = None
    try:
        usage = shutil.disk_usage(str(ctx.data_dir))
        disk = {
            "total": usage.total, "used": usage.used, "free": usage.free,
            "percent": round(usage.used / usage.total * 100, 1) if usage.total else 0.0,
        }
    except OSError:
        pass
    return {
        "cpu_count": os.cpu_count() or 1,
        "load": load,
        "memory": {
            "total": vm.total, "available": vm.available, "used": vm.used, "percent": vm.percent,
        },
        "disk": disk,
        "ffmpeg": ctx.ffmpeg_info(),
    }


def _translator_cached(ctx: AppContext, settings, ttl: float = 10.0, force: bool = False) -> dict[str, Any]:
    key = (settings.translator_backend, settings.translator_base_url, settings.translator_model)
    cache = getattr(ctx, "_translator_cache", None)
    now = time.time()
    if not force and cache and cache["key"] == key and now - cache["ts"] < ttl:
        return cache["value"]
    value = check_translator(settings)
    ctx._translator_cache = {"key": key, "ts": now, "value": value}
    return value


def _settings_payload(ctx: AppContext) -> dict[str, Any]:
    settings = ctx.settings.load()
    return {
        "settings": settings.model_dump(),
        "resolved": {
            "whisper_model_dir": resolved_model_dir(settings, str(ctx.data_dir)),
            "data_dir": str(ctx.data_dir),
            "work_dir": str(ctx.work_dir),
        },
        "env_locked": ctx.settings.env_locked(),
        "options": {
            "whisper_models": [{"value": k, "label": v} for k, v in MODEL_LABELS.items()],
            "compute_types": WHISPER_COMPUTE_TYPES,
            "languages": WHISPER_LANGUAGES,
            "translate_targets": ["简体中文", "繁体中文"],
            "backends": [
                {"value": "ollama", "label": "Ollama"},
                {"value": "llamacpp", "label": "llama.cpp"},
                {"value": "none", "label": "不翻译"},
            ],
            "chunk_options": [
                {"value": 300, "label": "5 分钟"}, {"value": 600, "label": "10 分钟"},
                {"value": 900, "label": "15 分钟"}, {"value": 1800, "label": "30 分钟"},
            ],
            "output_suffixes": [".zh.srt", ".chs.srt", ".zh-cn.srt", ".srt"],
        },
    }


def _error_status(code: str, default: int = 400) -> int:
    return {"not_found": 404, "subtitle_exists": 409, "active": 409, "not_active": 409,
            "outside_roots": 403, "excluded": 403, "not_writable": 409}.get(code, default)


def _task_row(db_path: str, task_id: int) -> dict[str, Any]:
    with db.session(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _task_out(row)


# --------------------------------------------------------------------------- scheduler
async def _scheduler_loop(ctx: AppContext, stop_event: asyncio.Event) -> None:
    try:
        await asyncio.sleep(0.8)
        if not stop_event.is_set() and ctx.settings.load().scan_on_startup:
            log.info("启动扫描媒体库…")
            await asyncio.to_thread(ctx.scanner.scan, "startup")
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        log.exception("启动扫描失败")

    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=15)
            break
        except asyncio.TimeoutError:
            pass
        try:
            settings = ctx.settings.load()
            interval = int(settings.scan_interval_minutes)
            if interval <= 0 or ctx.scanner.busy:
                continue
            with db.session(ctx.db_path) as conn:
                row = conn.execute("SELECT MAX(started_at) AS m FROM scan_runs").fetchone()
            last = float(row["m"]) if row and row["m"] else 0.0
            if time.time() - last >= interval * 60 - 1:
                log.info("定时扫描媒体库…")
                await asyncio.to_thread(ctx.scanner.scan, "schedule")
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("定时扫描异常")


# --------------------------------------------------------------------------- app factory
def create_app(ctx: AppContext | None = None) -> FastAPI:
    if ctx is None:
        ctx = build_context(data_dir_from_env())
    ctx.queue = QueueManager(ctx)
    ctx.scanner = LibraryScanner(ctx)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        stop_event = asyncio.Event()
        ctx.open_keeper()
        await ctx.queue.start()
        scheduler = asyncio.create_task(_scheduler_loop(ctx, stop_event), name="scan-scheduler")
        log.info("%s %s 已启动 · 数据目录 %s", APP_NAME, VERSION, ctx.data_dir)
        try:
            yield
        finally:
            stop_event.set()
            scheduler.cancel()
            await asyncio.gather(scheduler, return_exceptions=True)
            await ctx.queue.stop()
            ctx.close_keeper()
            log.info("%s 已停止", APP_NAME)

    app = FastAPI(
        title=APP_NAME, version=VERSION, lifespan=lifespan,
        docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
    )
    app.state.ctx = ctx

    public_api = {
        "/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/register", "/api/auth/logout",
    }

    @app.middleware("http")
    async def auth_guard(request: Request, call_next):
        request.state.user = None
        settings = ctx.settings.load()
        if settings.auth_enabled:
            token = request.cookies.get(auth.COOKIE_NAME)
            if token:
                request.state.user = auth.session_user(str(ctx.db_path), token)
            path = request.url.path
            if path.startswith("/api/") and path not in public_api and request.state.user is None:
                return JSONResponse(status_code=401, content={"detail": "请先登录", "code": "unauthorized"})
        return await call_next(request)

    # ------------------------------------------------------------------ auth
    def _auth_status(ctx_: AppContext, request: Request, enabled: bool) -> dict[str, Any]:
        user = getattr(request.state, "user", None)
        users = auth.count_users(str(ctx_.db_path))
        return {
            "enabled": enabled,
            "authenticated": (not enabled) or user is not None,
            "user": user,
            "has_users": users > 0,
            "registration_open": users == 0,
        }

    @app.get("/api/auth/status")
    def get_auth_status(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        return _auth_status(c, request, bool(c.settings.load().auth_enabled))

    @app.post("/api/auth/register")
    def post_auth_register(request: Request, payload: RegisterRequest) -> JSONResponse:
        c: AppContext = request.app.state.ctx
        try:
            user, token = auth.register_user(
                str(c.db_path), payload.username, payload.password,
                allow_existing=getattr(request.state, "user", None) is not None,
            )
        except auth.AuthError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.message) from exc
        db.add_event(c.db_path, f"新账号注册：{user['username']}", kind="auth")
        resp = JSONResponse({
            "ok": True, "user": user,
            "auth": {
                "enabled": bool(c.settings.load().auth_enabled), "authenticated": True,
                "user": user, "has_users": True, "registration_open": False,
            },
        })
        auth.set_session_cookie(resp, token)
        return resp

    @app.post("/api/auth/login")
    def post_auth_login(request: Request, payload: LoginRequest) -> JSONResponse:
        c: AppContext = request.app.state.ctx
        try:
            user, token = auth.login_user(str(c.db_path), payload.username, payload.password)
        except auth.AuthError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.message) from exc
        db.add_event(c.db_path, f"账号登录：{user['username']}", kind="auth")
        resp = JSONResponse({"ok": True, "user": user})
        auth.set_session_cookie(resp, token)
        return resp

    @app.post("/api/auth/logout")
    def post_auth_logout(request: Request) -> JSONResponse:
        c: AppContext = request.app.state.ctx
        user = getattr(request.state, "user", None)
        auth.logout(str(c.db_path), request.cookies.get(auth.COOKIE_NAME))
        if user:
            db.add_event(c.db_path, f"账号退出：{user['username']}", kind="auth")
        resp = JSONResponse({"ok": True})
        auth.clear_session_cookie(resp)
        return resp

    @app.post("/api/auth/password")
    def post_auth_password(request: Request, payload: PasswordChangeRequest) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        user = getattr(request.state, "user", None)
        if user is None:
            raise HTTPException(status_code=401, detail="请先登录")
        try:
            auth.change_password(
                str(c.db_path), int(user["id"]), payload.old_password, payload.new_password,
                keep_token=request.cookies.get(auth.COOKIE_NAME),
            )
        except auth.AuthError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.message) from exc
        db.add_event(c.db_path, f"账号修改密码：{user['username']}", kind="auth")
        return {"ok": True}

    # ------------------------------------------------------------------ health/system
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "name": APP_NAME, "version": VERSION}

    @app.get("/api/system")
    def system_info(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        brief = _system_brief(c)
        return {
            "name": APP_NAME, "version": VERSION,
            "hostname": socket.gethostname(), "platform": platform.platform(),
            "python": sys.version.split()[0],
            "uptime_seconds": round(time.time() - c.started_at, 1),
            "data_dir": str(c.data_dir), "work_dir": str(c.work_dir),
            **brief,
        }

    @app.get("/api/dashboard")
    def dashboard(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        settings = c.settings.load()
        with db.session(c.db_path) as conn:
            counts = _task_counts(conn)
            library = _library_counts(conn)
            active = [_task_out(r) for r in conn.execute(
                "SELECT * FROM tasks WHERE status = 'running' ORDER BY id LIMIT 4"
            ).fetchall()]
            queued_next = [_task_out(r) for r in conn.execute(
                "SELECT * FROM tasks WHERE status = 'queued' ORDER BY priority DESC, id ASC LIMIT 3"
            ).fetchall()]
            recent = [_task_out(r) for r in conn.execute(
                "SELECT * FROM tasks WHERE status != 'queued' ORDER BY updated_at DESC, id DESC LIMIT 6"
            ).fetchall()]
            events = [dict(r) for r in conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT 8"
            ).fetchall()]
            scan_row = conn.execute("SELECT * FROM scan_runs ORDER BY id DESC LIMIT 1").fetchone()
            done_24h = conn.execute(
                "SELECT COUNT(*) AS c FROM tasks WHERE status = 'done' AND finished_at >= ?",
                (time.time() - 86400,),
            ).fetchone()["c"]
        return {
            "version": VERSION,
            "queue": {"paused": c.queue.paused, "limit": settings.max_concurrent_tasks,
                      "done_24h": int(done_24h), **counts},
            "library": library,
            "active": active,
            "next": queued_next,
            "recent": recent,
            "events": events,
            "last_scan": dict(scan_row) if scan_row else None,
            "engines": {
                "whisper": whisper_status(settings, str(c.data_dir)),
                "translator": _translator_cached(c, settings),
            },
            "system": {
                "memory": _system_brief(c)["memory"],
                "load": _system_brief(c)["load"],
                "disk": _system_brief(c)["disk"],
            },
            "server_time": time.time(),
        }

    # ------------------------------------------------------------------ settings
    @app.get("/api/settings")
    def get_settings(request: Request) -> dict[str, Any]:
        return _settings_payload(request.app.state.ctx)

    @app.put("/api/settings")
    async def put_settings(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        before = c.settings.load()
        try:
            c.settings.save(payload)
        except ValidationError as exc:
            parts = []
            for err in exc.errors():
                loc = ".".join(str(p) for p in err.get("loc", ())) or "settings"
                parts.append(f"{loc}: {err.get('msg', '无效值')}")
            raise HTTPException(status_code=422, detail="；".join(parts)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        after = c.settings.load()
        if (before.exclude_patterns, before.media_roots) != (after.exclude_patterns, after.media_roots):
            try:
                c.scanner.apply_exclusions()
            except Exception:  # noqa: BLE001
                log.exception("应用排除规则失败")
        c.notify_queue()
        return _settings_payload(c)

    # ------------------------------------------------------------------ engines
    @app.get("/api/engines/status")
    def engines_status(request: Request, refresh: bool = False) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        settings = c.settings.load()
        return {
            "whisper": whisper_status(settings, str(c.data_dir)),
            "translator": _translator_cached(c, settings, force=refresh),
        }

    @app.post("/api/engines/whisper/prepare")
    async def engines_whisper_prepare(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        settings = c.settings.load()
        result = await asyncio.to_thread(prepare_whisper, settings, str(c.data_dir))
        if result.get("ok"):
            db.add_event(c.db_path, f"Whisper 模型 {settings.whisper_model} 已就绪", kind="engine")
        else:
            db.add_event(c.db_path, f"Whisper 模型准备失败：{result.get('error', '')}", level="error", kind="engine")
        return result

    @app.post("/api/engines/whisper/unload")
    def engines_whisper_unload(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        unloaded = clear_model_cache()
        if unloaded:
            db.add_event(c.db_path, "已卸载 Whisper 模型，释放内存", kind="engine")
        return {"ok": True, "unloaded": unloaded}

    @app.post("/api/engines/translator/models")
    def engines_translator_models(request: Request, payload: TranslatorModelsRequest) -> dict[str, Any]:
        return list_translator_models(payload.backend, payload.base_url)

    @app.post("/api/engines/translator/test")
    def engines_translator_test(request: Request, payload: TestTranslateRequest) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        settings = c.settings.load()
        text = payload.text.strip()
        if not text:
            raise HTTPException(status_code=422, detail="测试文本不能为空")
        if settings.translator_backend == "none":
            return {"ok": True, "translation": text, "detail": "当前未启用翻译，返回原文"}
        try:
            translator = build_translator(settings)
            started = time.monotonic()
            translated = translator.test(text, target=settings.translate_target, hint=settings.translate_hint)
            return {
                "ok": True, "translation": translated,
                "elapsed_seconds": round(time.monotonic() - started, 2),
            }
        except TranslatorError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:  # noqa: BLE001
            log.exception("测试翻译异常")
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # ------------------------------------------------------------------ scans
    @app.post("/api/scan")
    async def trigger_scan(request: Request, payload: ScanRequest | None = None) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        root = payload.root if payload else None
        return await asyncio.to_thread(c.scanner.scan, "manual", root)

    @app.get("/api/scans")
    def scans(request: Request, limit: int = Query(default=10, ge=1, le=50)) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        items = list_scans(str(c.db_path), limit)
        return {"items": items, "last": items[0] if items else None}

    # ------------------------------------------------------------------ tasks
    @app.get("/api/tasks")
    def list_tasks(
        request: Request, status: str = "all", q: str = "",
        limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        where: list[str] = []
        params: list[Any] = []
        if status == "active":
            where.append("status IN ('queued', 'running')")
        elif status in TASK_STATUSES:
            where.append("status = ?")
            params.append(status)
        keyword = q.strip()
        if keyword:
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("video_path LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        order = (
            " ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END ASC, "
            "CASE WHEN status = 'queued' THEN priority ELSE 0 END DESC, "
            "CASE WHEN status = 'queued' THEN id ELSE 0 END ASC, updated_at DESC, id DESC"
        )
        with db.session(c.db_path) as conn:
            total = int(conn.execute(f"SELECT COUNT(*) AS c FROM tasks{clause}", params).fetchone()["c"])
            rows = conn.execute(
                f"SELECT * FROM tasks{clause}{order} LIMIT ? OFFSET ?", (*params, limit, offset)
            ).fetchall()
            counts = _task_counts(conn)
        return {"items": [_task_out(r) for r in rows], "total": total, "counts": counts}

    @app.post("/api/tasks")
    def create_task(request: Request, payload: TaskCreateRequest) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        result = c.scanner.add_video(payload.video_path, priority=payload.priority)
        if not result.get("ok"):
            raise HTTPException(status_code=_error_status(result.get("code", ""), 400),
                                detail=result.get("error", "无法加入队列"))
        row = result["task"]
        return {"ok": True, "created": result.get("created", False), "task": _task_out(row)}

    @app.post("/api/tasks/clear")
    def clear_tasks(request: Request, payload: ClearTasksRequest) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        removed = 0
        with db.session(c.db_path) as conn:
            rows = conn.execute(
                "SELECT id, video_path FROM tasks WHERE status = ?", (payload.status,)
            ).fetchall()
            for row in rows:
                conn.execute("DELETE FROM tasks WHERE id = ?", (row["id"],))
                conn.execute(
                    "UPDATE media SET status = 'ignored' WHERE path = ? AND status != 'has_zh'",
                    (row["video_path"],),
                )
                removed += 1
        for row in rows:
            shutil.rmtree(c.work_dir / f"task-{row['id']}", ignore_errors=True)
        if removed:
            db.add_event(c.db_path, f"清理了 {removed} 条已结束任务记录", kind="queue")
        return {"ok": True, "removed": removed}

    @app.post("/api/tasks/retry-failed")
    def retry_failed_tasks(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        now = time.time()
        settings = c.settings.load()
        queued: list[int] = []
        skipped: list[dict[str, Any]] = []
        with db.session(c.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status = 'failed' ORDER BY id ASC"
            ).fetchall()
            for row in rows:
                name = os.path.basename(row["video_path"])
                if not os.path.isfile(row["video_path"]):
                    skipped.append({"id": row["id"], "video_name": name, "reason": "源文件不存在"})
                    continue
                if is_excluded(row["video_path"], settings.exclude_patterns, settings.media_roots):
                    skipped.append({"id": row["id"], "video_name": name, "reason": "已被排除规则忽略"})
                    continue
                conn.execute(
                    "UPDATE tasks SET status = 'queued', stage = 'probe', error = '', message = '等待重试', "
                    "progress = 0, attempts = 0, started_at = NULL, finished_at = NULL, cancel_requested = 0, "
                    "next_run_at = 0, updated_at = ? WHERE id = ?",
                    (now, row["id"]),
                )
                conn.execute(
                    "UPDATE media SET status = 'tracked' WHERE path = ? AND status != 'has_zh'",
                    (row["video_path"],),
                )
                queued.append(row["id"])
        if queued:
            db.add_event(c.db_path, f"批量重新加入队列：{len(queued)} 个失败任务", kind="queue")
            c.notify_queue()
        return {"ok": True, "queued": len(queued), "skipped": len(skipped), "skipped_items": skipped}

    @app.get("/api/tasks/{task_id}")
    def get_task(request: Request, task_id: int) -> dict[str, Any]:
        return _task_row(request.app.state.ctx.db_path, task_id)

    @app.post("/api/tasks/{task_id}/retry")
    def retry_task(request: Request, task_id: int) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        now = time.time()
        with db.session(c.db_path) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="任务不存在")
            if row["status"] in ("queued", "running"):
                raise HTTPException(status_code=409, detail="任务已在队列中或正在处理")
            if row["status"] == "done":
                raise HTTPException(status_code=409, detail="任务已完成，如需重新生成请在媒体库中重新加入队列")
            if not os.path.isfile(row["video_path"]):
                raise HTTPException(status_code=409, detail="源文件不存在，无法重试")
            settings = c.settings.load()
            if is_excluded(row["video_path"], settings.exclude_patterns, settings.media_roots):
                raise HTTPException(status_code=403, detail="该路径已被排除规则忽略")
            conn.execute(
                "UPDATE tasks SET status = 'queued', stage = 'probe', error = '', message = '等待重试', "
                "progress = 0, attempts = 0, started_at = NULL, finished_at = NULL, cancel_requested = 0, "
                "next_run_at = 0, updated_at = ? WHERE id = ?",
                (now, task_id),
            )
            conn.execute(
                "UPDATE media SET status = 'tracked' WHERE path = ? AND status != 'has_zh'",
                (row["video_path"],),
            )
        db.add_event(c.db_path, f"重新加入队列：{os.path.basename(row['video_path'])}", kind="task", task_id=task_id)
        c.notify_queue()
        return _task_row(c.db_path, task_id)

    @app.post("/api/tasks/{task_id}/cancel")
    def cancel_task(request: Request, task_id: int) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        task = _task_row(c.db_path, task_id)
        result = c.queue.cancel(task_id)
        if not result.get("ok"):
            code = result.get("code", "")
            raise HTTPException(status_code=404 if code == "not_found" else 409, detail=result.get("error", "取消失败"))
        updated = _task_row(c.db_path, task_id)
        return {"ok": True, "result": result, "task": updated}


    @app.post("/api/tasks/{task_id}/priority")
    def set_priority(request: Request, task_id: int, payload: PriorityRequest) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        with db.session(c.db_path) as conn:
            row = conn.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="任务不存在")
            if row["status"] in ("queued", "running"):
                conn.execute(
                    "UPDATE tasks SET priority = ?, updated_at = ? WHERE id = ?",
                    (payload.priority, time.time(), task_id),
                )
        c.notify_queue()
        return _task_row(c.db_path, task_id)

    @app.delete("/api/tasks/{task_id}")
    def delete_task(request: Request, task_id: int) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        with db.session(c.db_path) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="任务不存在")
            if row["status"] == "running":
                raise HTTPException(status_code=409, detail="任务正在处理中，请先取消再删除")
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.execute(
                "UPDATE media SET status = 'ignored', task_id = NULL WHERE path = ? AND status != 'has_zh'",
                (row["video_path"],),
            )
        shutil.rmtree(c.work_dir / f"task-{task_id}", ignore_errors=True)
        return {"ok": True}

    @app.get("/api/tasks/{task_id}/subtitle")
    def task_subtitle(request: Request, task_id: int) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        task = _task_row(c.db_path, task_id)
        path = task.get("output_path") or ""
        if not path or not os.path.isfile(path):
            raise HTTPException(status_code=404, detail="字幕文件尚未生成或已被移除")
        try:
            size = os.path.getsize(path)
            if size > 2 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="字幕文件过大，无法在线预览")
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                content = fh.read()
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"读取字幕失败：{exc}") from exc
        return {"ok": True, "path": path, "size": size, "content": content}

    # ------------------------------------------------------------------ media
    @app.get("/api/media")
    def list_media(
        request: Request, status: str = "missing", q: str = "",
        limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        where: list[str] = []
        params: list[Any] = []
        if status in ("missing", "ignored", "has_zh", "tracked"):
            where.append("m.status = ?")
            params.append(status)
        keyword = q.strip()
        if keyword:
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("m.path LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        order = (
            " ORDER BY CASE m.status WHEN 'missing' THEN 0 WHEN 'tracked' THEN 1 "
            "WHEN 'ignored' THEN 2 ELSE 3 END ASC, m.path ASC"
        )
        with db.session(c.db_path) as conn:
            total = int(conn.execute(
                f"SELECT COUNT(*) AS c FROM media m{clause}", params
            ).fetchone()["c"])
            rows = conn.execute(
                f"SELECT m.*, t.id AS task_ref, t.status AS task_status, t.progress AS task_progress, "
                f"t.error AS task_error FROM media m LEFT JOIN tasks t ON t.video_path = m.path"
                f"{clause}{order} LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
            counts = _media_counts(conn)
        return {"items": [_media_out(r) for r in rows], "total": total, "counts": counts}

    @app.post("/api/media/{media_id}/enqueue")
    def enqueue_media(request: Request, media_id: int) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        result = c.scanner.enqueue_media(media_id)
        if not result.get("ok"):
            raise HTTPException(status_code=_error_status(result.get("code", "")),
                                detail=result.get("error", "无法加入队列"))
        return {"ok": True, "created": result.get("created", False), "task": _task_out(result["task"])}

    @app.post("/api/media/{media_id}/ignore")
    def ignore_media(request: Request, media_id: int) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        result = c.scanner.ignore_media(media_id)
        if not result.get("ok"):
            raise HTTPException(status_code=_error_status(result.get("code", "")),
                                detail=result.get("error", "操作失败"))
        return {"ok": True}

    # ------------------------------------------------------------------ queue
    @app.post("/api/queue/pause")
    def queue_pause(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        c.queue.pause()
        return {"ok": True, "paused": c.queue.paused}

    @app.post("/api/queue/resume")
    def queue_resume(request: Request) -> dict[str, Any]:
        c: AppContext = request.app.state.ctx
        c.queue.resume()
        return {"ok": True, "paused": c.queue.paused}

    # ------------------------------------------------------------------ static frontend
    index_file = STATIC_DIR / "index.html"
    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> Any:
        if index_file.is_file():
            return FileResponse(str(index_file), headers={"Cache-Control": "no-cache"})
        return JSONResponse({"name": APP_NAME, "version": VERSION, "message": "前端资源未安装"})

    @app.exception_handler(Exception)
    async def unhandled_exception(_request: Request, exc: Exception) -> JSONResponse:  # pragma: no cover
        log.exception("未处理异常：%s", exc)
        return JSONResponse(status_code=500, content={"detail": "服务内部错误，请查看日志"})

    return app
