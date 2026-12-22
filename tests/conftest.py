"""测试公共设施：隔离的数据目录、假的转写/翻译引擎、媒体夹具。"""

from __future__ import annotations

import os
import sys
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import pipeline  # noqa: E402
from app.audio import MediaInfo, AudioError  # noqa: E402
from app.engines.base import (  # noqa: E402
    TranscribeResult, TranscriptSegment, TranslatorError, TranslationFormatError,
)
from app.main import build_context, create_app  # noqa: E402


def write_wav(path: Path, seconds: float, rate: int = 16000, channels: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(round(seconds * rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames * channels)


def write_video(path: Path, data: bytes = b"fake-video-data" * 64) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def wait_task(client: TestClient, task_id: int, statuses=("done",), timeout: float = 12.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    last: dict[str, Any] | None = None
    while time.time() < deadline:
        resp = client.get(f"/api/tasks/{task_id}")
        assert resp.status_code == 200, resp.text
        last = resp.json()
        if last["status"] in statuses:
            return last
        time.sleep(0.05)
    raise AssertionError(f"task {task_id} 未在 {timeout}s 内进入 {statuses}，最后状态：{last}")


def find_task(client: TestClient, name: str) -> dict[str, Any]:
    resp = client.get("/api/tasks", params={"q": name, "status": "all"})
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert items, f"未找到任务：{name}"
    return items[0]


class FakeTranscriber:
    def __init__(self, state: "FakeState"):
        self.state = state
        self.name = "fake-whisper"

    def transcribe(self, audio_path: str, *, on_progress=None, abort_check=None):
        self.state.transcribe_calls.append(os.path.basename(audio_path))
        if self.state.transcribe_hook is not None:
            self.state.transcribe_hook(audio_path, on_progress, abort_check)
        if abort_check is not None:
            abort_check()
        if on_progress is not None:
            on_progress(0.5, "部分结果")
        chunk_idx = self.state.next_chunk_index(audio_path)
        segments = [
            TranscriptSegment(start=0.5 + i * 10, end=2.0 + i * 10, text=f"line {chunk_idx}-{i}")
            for i in range(self.state.segments_per_chunk)
        ]
        if on_progress is not None:
            on_progress(1.0, "")
        if abort_check is not None:
            abort_check()
        language = self.state.chunk_languages.get(chunk_idx, self.state.language)
        return TranscribeResult(segments=segments, language=language, language_probability=0.99)


class FakeTranslator:
    def __init__(self, state: "FakeState"):
        self.state = state
        self.name = "fake"

    def translate(self, texts, *, target: str, hint: str = ""):
        self.state.translate_calls.append(list(texts))
        self.state.translate_hints.append(hint)
        if self.state.translator_hook is not None:
            self.state.translator_hook(texts)
        return [f"[{target}] {t}" for t in texts]


@dataclass
class FakeState:
    segments_per_chunk: int = 2
    language: str = "en"
    default_duration: float = 150.0
    durations: dict[str, float] = field(default_factory=dict)
    chunk_languages: dict[int, str] = field(default_factory=dict)
    no_audio_names: set[str] = field(default_factory=set)
    corrupt_names: set[str] = field(default_factory=set)
    embedded_zh_names: set[str] = field(default_factory=set)
    hard_zh_names: set[str] = field(default_factory=set)
    hard_probe_calls: list[str] = field(default_factory=list)
    transcribe_calls: list[str] = field(default_factory=list)
    translate_calls: list[list[str]] = field(default_factory=list)
    translate_hints: list[str] = field(default_factory=list)
    probe_calls: list[str] = field(default_factory=list)
    extract_calls: list[str] = field(default_factory=list)
    extract_hook: Callable[[str, Callable[[], str | None] | None], None] | None = None
    transcribe_hook: Callable[[str, Any, Any], None] | None = None
    translator_hook: Callable[[list[str]], None] | None = None

    def next_chunk_index(self, audio_path: str) -> int:
        base = os.path.basename(audio_path)
        digits = "".join(ch for ch in base if ch.isdigit())
        return int(digits) if digits else 0

    def duration_for(self, video_path: str) -> float:
        name = os.path.basename(video_path)
        return float(self.durations.get(name, self.default_duration))


@dataclass
class Env:
    ctx: Any
    data_dir: Path
    media: Path
    fake: FakeState
    app: Any = None


def _fake_probe(state: FakeState):
    def probe(path: str) -> MediaInfo:
        state.probe_calls.append(path)
        name = os.path.basename(path)
        if name in state.corrupt_names:
            raise AudioError("无法解析媒体文件，文件可能已损坏")
        if name in state.no_audio_names:
            return MediaInfo(duration=state.duration_for(path), has_audio=False, has_video=True, audio_streams=0)
        return MediaInfo(duration=state.duration_for(path), has_audio=True, has_video=True, audio_streams=1)
    return probe


def _fake_extract(state: FakeState):
    def extract(
        video_path: str, wav_path: str, *, sample_rate: int = 16000, timeout: float = 3600,
        abort_check=None, on_progress=None, total_duration: float = 0.0, stall_timeout: float = 180.0,
    ) -> str:
        state.extract_calls.append(os.path.basename(video_path))
        if state.extract_hook is not None:
            state.extract_hook(video_path, abort_check)
        if abort_check is not None:
            reason = abort_check()
            if reason:
                from app.audio import AudioAborted
                raise AudioAborted(reason)
        if on_progress is not None:
            on_progress(0.5)
        write_wav(Path(wav_path), max(1.0, state.duration_for(video_path)))
        if on_progress is not None:
            on_progress(1.0)
        return wav_path
    return extract


DEFAULT_SETTINGS: dict[str, Any] = {
    "scan_on_startup": False,
    "scan_interval_minutes": 0,
    "min_file_size_mb": 0,
    "chunk_seconds": 60,
    "whisper_model": "small",
    "whisper_language": "auto",
    "translator_backend": "ollama",
    "translator_batch_size": 2,
    "translator_batch_chars": 200,
    "task_max_attempts": 3,
    "max_concurrent_tasks": 1,
    "hard_subtitle_detect": False,
    "auth_enabled": False,
}


@pytest.fixture
def env(tmp_path, monkeypatch) -> Env:
    media = tmp_path / "media"
    (media / "movies").mkdir(parents=True)
    data_dir = tmp_path / "data"
    ctx = build_context(data_dir, environ={})
    ctx.settings.save({"media_roots": [str(media)], **DEFAULT_SETTINGS})
    fake = FakeState()
    monkeypatch.setattr(pipeline, "build_transcriber", lambda settings, data_dir: FakeTranscriber(fake))
    monkeypatch.setattr(pipeline, "build_translator", lambda settings: FakeTranslator(fake))
    monkeypatch.setattr(pipeline.audio, "probe_media", _fake_probe(fake))
    monkeypatch.setattr(pipeline.audio, "extract_audio", _fake_extract(fake))
    monkeypatch.setattr(
        pipeline.audio, "has_embedded_chinese_subtitle",
        lambda path: os.path.basename(path) in fake.embedded_zh_names,
    )
    monkeypatch.setattr(pipeline.hard_subtitle, "ocr_available", lambda: True)

    def fake_hard_subtitle(path: str, duration: float = 0.0) -> bool:
        fake.hard_probe_calls.append(os.path.basename(path))
        return os.path.basename(path) in fake.hard_zh_names

    monkeypatch.setattr(pipeline.hard_subtitle, "has_chinese_hard_subtitle", fake_hard_subtitle)
    return Env(ctx=ctx, data_dir=data_dir, media=media, fake=fake)


@pytest.fixture
def client(env: Env):
    app = create_app(env.ctx)
    env.app = app
    with TestClient(app) as test_client:
        yield test_client
