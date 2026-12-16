"""API 请求体模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ScanRequest(BaseModel):
    root: str | None = None


class TestTranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class PriorityRequest(BaseModel):
    priority: int = Field(default=0, ge=-100, le=100)


class TaskCreateRequest(BaseModel):
    video_path: str = Field(min_length=1)
    priority: int = Field(default=0, ge=-100, le=100)


class ClearTasksRequest(BaseModel):
    status: Literal["done", "failed", "canceled"]


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class PasswordChangeRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class TranslatorModelsRequest(BaseModel):
    backend: Literal["ollama", "llamacpp"] = "ollama"
    base_url: str = Field(min_length=1, max_length=500)
