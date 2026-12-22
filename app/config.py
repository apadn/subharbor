"""应用设置：默认值、SQLite 持久化、环境变量覆盖。"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .exclusions import normalize_rule

APP_NAME = "SubHarbor"
VERSION = "1.1.11"

ENV_PREFIX = "SUBHARBOR_"
DATA_DIR_ENV = "SUBHARBOR_DATA_DIR"
FFMPEG_BIN_ENV = "SUBHARBOR_FFMPEG_BIN"

DEFAULT_VIDEO_EXTENSIONS = [
    ".mkv", ".mp4", ".avi", ".mov", ".m4v", ".ts", ".m2ts", ".wmv",
    ".flv", ".webm", ".mpg", ".mpeg", ".rmvb",
]
DEFAULT_SUBTITLE_EXTENSIONS = [".srt", ".ass", ".ssa", ".vtt"]
WHISPER_MODELS = ["tiny", "base", "small", "medium", "sensevoice"]
WHISPER_COMPUTE_TYPES = ["int8", "int8_float32", "float32"]
WHISPER_LANGUAGES = [
    {"value": "auto", "label": "自动检测"},
    {"value": "zh", "label": "中文（普通话）"},
    {"value": "yue", "label": "粤语（含粤语/普通话混合，译为书面中文）"},
    {"value": "en", "label": "英语"},
    {"value": "ja", "label": "日语"},
    {"value": "ko", "label": "韩语"},
    {"value": "fr", "label": "法语"},
    {"value": "de", "label": "德语"},
    {"value": "es", "label": "西班牙语"},
    {"value": "ru", "label": "俄语"},
]


class Settings(BaseModel):
    """全部运行时可调参数。字段顺序即界面/文档里的分组顺序。"""

    # ---- 媒体与扫描 ----
    media_roots: list[str] = Field(default_factory=lambda: ["/media"])
    exclude_patterns: list[str] = Field(default_factory=list)
    video_extensions: list[str] = Field(default_factory=lambda: list(DEFAULT_VIDEO_EXTENSIONS))
    subtitle_extensions: list[str] = Field(default_factory=lambda: list(DEFAULT_SUBTITLE_EXTENSIONS))
    output_suffix: str = ".zh.srt"
    auto_generate: bool = True
    hard_subtitle_detect: bool = True
    scan_on_startup: bool = True
    scan_interval_minutes: int = Field(default=30, ge=0, le=10080)
    min_file_size_mb: int = Field(default=1, ge=0, le=102400)

    # ---- Whisper 语音识别 ----
    whisper_model: str = "small"
    whisper_device: Literal["cpu"] = "cpu"
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int = Field(default=2, ge=1, le=64)
    whisper_beam_size: int = Field(default=1, ge=1, le=10)
    whisper_vad: bool = True
    whisper_language: str = "auto"
    whisper_initial_prompt: str = ""
    whisper_model_dir: str = ""
    whisper_local_only: bool = False
    chunk_seconds: int = Field(default=600, ge=60, le=3600)

    # ---- 本地翻译 ----
    translator_backend: Literal["ollama", "llamacpp", "none"] = "ollama"
    translator_base_url: str = "http://host.docker.internal:11434"
    translator_model: str = "qwen2.5:1.5b-instruct"
    translator_num_ctx: int = Field(default=4096, ge=512, le=131072)
    translator_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    translator_timeout_seconds: int = Field(default=180, ge=10, le=3600)
    translator_batch_size: int = Field(default=12, ge=1, le=50)
    translator_batch_chars: int = Field(default=900, ge=100, le=4000)
    translate_target: Literal["简体中文", "繁体中文"] = "简体中文"
    translate_hint: str = ""
    bilingual: bool = False

    # ---- 队列与资源 ----
    max_concurrent_tasks: int = Field(default=1, ge=1, le=4)
    task_max_attempts: int = Field(default=3, ge=1, le=10)
    keep_temp_files: bool = False

    # ---- 访问控制 ----
    auth_enabled: bool = True

    @field_validator("media_roots")
    @classmethod
    def _norm_roots(cls, value: list[str]) -> list[str]:
        roots: list[str] = []
        for raw in value:
            text = str(raw).strip()
            if not text:
                continue
            norm = os.path.normpath(text)
            if norm not in roots:
                roots.append(norm)
        return roots

    @field_validator("exclude_patterns")
    @classmethod
    def _norm_exclude_patterns(cls, value: list[str]) -> list[str]:
        rules: list[str] = []
        seen: set[str] = set()
        for raw in value:
            text = str(raw).strip()
            if not text:
                continue
            rule = normalize_rule(text)
            if not rule:
                raise ValueError(f"无效排除规则：{raw}")
            key = rule.casefold()
            if key not in seen:
                seen.add(key)
                rules.append(rule)
        return rules

    @field_validator("video_extensions", "subtitle_extensions")
    @classmethod
    def _norm_exts(cls, value: list[str]) -> list[str]:
        exts: list[str] = []
        for raw in value:
            text = str(raw).strip().lower()
            if not text:
                continue
            if not text.startswith("."):
                text = "." + text
            if "/" in text or "\\" in text or " " in text:
                raise ValueError(f"无效扩展名：{raw}")
            if text not in exts:
                exts.append(text)
        if not exts:
            raise ValueError("至少需要一个扩展名")
        return exts

    @field_validator("output_suffix")
    @classmethod
    def _check_suffix(cls, value: str) -> str:
        text = value.strip().lower()
        if not text.startswith(".") or "/" in text or "\\" in text or len(text) < 2:
            raise ValueError("输出后缀必须以 . 开头且不能包含路径分隔符")
        if not any(text.endswith(ext) for ext in DEFAULT_SUBTITLE_EXTENSIONS):
            raise ValueError("输出后缀必须以 .srt / .ass / .vtt 等字幕扩展名结尾")
        return text

    @field_validator("translator_base_url")
    @classmethod
    def _check_base_url(cls, value: str) -> str:
        text = value.strip().rstrip("/")
        if not (text.startswith("http://") or text.startswith("https://")):
            raise ValueError("翻译服务地址必须以 http:// 或 https:// 开头")
        return text

    @field_validator("whisper_model")
    @classmethod
    def _check_model(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Whisper 模型不能为空")
        return text

    @field_validator("chunk_seconds")
    @classmethod
    def _chunk_multiple(cls, value: int) -> int:
        if value < 60:
            raise ValueError("分段时长不能小于 60 秒")
        return value


def parse_env_value(field_name: str, raw: str, default: Any) -> Any:
    """按默认值的类型解析环境变量。"""
    if isinstance(default, bool):
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(default, list):
        return [item.strip() for item in raw.split(",") if item.strip()]
    if isinstance(default, int):
        return int(raw.strip())
    if isinstance(default, float):
        return float(raw.strip())
    return raw.strip()


def env_overrides(environ: dict[str, str] | None = None) -> dict[str, Any]:
    environ = os.environ if environ is None else environ
    result: dict[str, Any] = {}
    for name, field in Settings.model_fields.items():
        key = ENV_PREFIX + name.upper()
        if key not in environ or environ[key] == "":
            continue
        default = field.get_default(call_default_factory=True)
        try:
            result[name] = parse_env_value(name, environ[key], default)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"环境变量 {key} 无法解析：{exc}") from exc
    return result


class SettingsStore:
    """设置读写入口。优先级：环境变量 > 数据库持久化 > 内置默认值。"""

    def __init__(self, db_path: str, environ: dict[str, str] | None = None):
        self.db_path = db_path
        self._environ = environ

    def _env(self) -> dict[str, str]:
        return os.environ if self._environ is None else self._environ

    def env_locked(self) -> list[str]:
        return sorted(env_overrides(self._env()).keys())

    def _persisted(self) -> dict[str, Any]:
        conn = sqlite3.connect(self.db_path, timeout=15)
        try:
            row = conn.execute("SELECT value FROM kv WHERE key = 'settings'").fetchone()
        finally:
            conn.close()
        if not row:
            return {}
        try:
            data = json.loads(row[0])
        except (TypeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def load(self) -> Settings:
        merged = Settings().model_dump()
        merged.update(self._persisted())
        merged.update(env_overrides(self._env()))
        return Settings(**merged)

    def save(self, patch: dict[str, Any]) -> Settings:
        if not isinstance(patch, dict):
            raise ValueError("设置必须是 JSON 对象")
        unknown = sorted(set(patch) - set(Settings.model_fields))
        if unknown:
            raise ValueError(f"未知设置项：{', '.join(unknown)}")
        locked = set(env_overrides(self._env()))
        allowed = {k: v for k, v in patch.items() if k not in locked}
        persisted = self._persisted()
        persisted.update(allowed)
        persisted = {k: v for k, v in persisted.items() if k not in locked}
        # 校验后的结果才写库，避免脏数据落盘
        validated = Settings(**{**Settings().model_dump(), **persisted, **env_overrides(self._env())})
        clean = {k: getattr(validated, k) for k in persisted}
        conn = sqlite3.connect(self.db_path, timeout=15)
        try:
            conn.execute(
                "INSERT INTO kv (key, value) VALUES ('settings', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (json.dumps(clean, ensure_ascii=False),),
            )
            conn.commit()
        finally:
            conn.close()
        return self.load()


def data_dir_from_env(environ: dict[str, str] | None = None) -> str:
    environ = os.environ if environ is None else environ
    return os.path.normpath(environ.get(DATA_DIR_ENV, "/data"))


def ffmpeg_bin() -> str:
    return os.environ.get(FFMPEG_BIN_ENV) or "ffmpeg"


def resolved_model_dir(settings: Settings, data_dir: str) -> str:
    if settings.whisper_model_dir.strip():
        return os.path.normpath(settings.whisper_model_dir.strip())
    return os.path.join(data_dir, "models", "whisper")
