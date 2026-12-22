"""SenseVoice 引擎、模型状态与粤语判定测试。"""

from __future__ import annotations

import sys
import types
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.config import Settings
from app.engines import sensevoice as sv
from app.engines.sensevoice import (
    SenseVoiceEngine,
    clean_sense_language,
    looks_like_cantonese,
    prepare_sensevoice,
    sensevoice_status,
)


def _write_wav(path: Path, seconds: float = 2.0, rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # 用轻微噪声避免归一化出现除零
    samples = (np.random.default_rng(0).standard_normal(int(seconds * rate)) * 200).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(samples.tobytes())


def _touch_model(model_dir: Path) -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "model.int8.onnx").write_bytes(b"0" * (50 * 1024 * 1024))
    (model_dir / "tokens.txt").write_bytes(b"0" * (11 * 1024))


class FakeStream:
    def __init__(self, result):
        self.result = result

    def accept_waveform(self, rate, audio):
        self.rate = rate
        self.audio = audio


class FakeRecognizer:
    init_kwargs: list[dict] = []
    texts = ["你讲咩啊大声啲啊。", "唔该晒。"]
    langs = ["<|yue|>", "<|yue|>"]

    @classmethod
    def from_sense_voice(cls, **kwargs):
        cls.init_kwargs.append(kwargs)
        return cls()

    def create_stream(self):
        return FakeStream(SimpleNamespace(text="", lang=""))

    def decode_stream(self, stream):
        idx = len(self._seq) if hasattr(self, "_seq") else 0
        self._seq = getattr(self, "_seq", []) + [1]
        stream.result = SimpleNamespace(
            text=self.texts[min(idx, len(self.texts) - 1)],
            lang=self.langs[min(idx, len(self.langs) - 1)],
        )


@pytest.fixture
def fake_sv(tmp_path, monkeypatch):
    model_dir = tmp_path / "models" / "sensevoice"
    _touch_model(model_dir)
    FakeRecognizer.init_kwargs = []
    FakeRecognizer.texts = ["你讲咩啊大声啲啊。", "唔该晒。"]
    FakeRecognizer.langs = ["<|yue|>", "<|yue|>"]
    module = types.ModuleType("sherpa_onnx")
    module.OfflineRecognizer = FakeRecognizer
    monkeypatch.setitem(sys.modules, "sherpa_onnx", module)
    sv.clear_model_cache()
    yield model_dir
    sv.clear_model_cache()


def test_language_tag_helpers():
    assert clean_sense_language("<|yue|>") == "yue"
    assert clean_sense_language("<|zh|>") == "zh"
    assert clean_sense_language("<|nospeech|>") == ""
    assert looks_like_cantonese("喂，你讲咩啊？唔好走咗去。")
    assert not looks_like_cantonese("你好，请问现在几点？")


def test_status_and_local_only_prepare_without_model(tmp_path, monkeypatch):
    settings = Settings(
        whisper_model="sensevoice", whisper_model_dir=str(tmp_path / "models"),
        whisper_local_only=True,
    )
    status = sensevoice_status(settings, str(tmp_path / "data"))
    assert status["model"] == "sensevoice"
    assert status["present"] is False
    assert status["loaded"] is False
    assert status["approx_download_mb"] == 240
    assert "model.int8.onnx" in status["detail"] and "tokens.txt" in status["detail"]

    result = prepare_sensevoice(settings, str(tmp_path / "data"))
    assert result["ok"] is False
    assert "本地模式已开启" in result["error"]


def test_engine_transcribes_groups_with_timestamps_and_language(tmp_path, monkeypatch, fake_sv):
    wav = tmp_path / "audio.wav"
    _write_wav(wav, 3.0)

    def fake_vad(audio, options):
        assert options.max_speech_duration_s == 8.0
        return [{"start": 0, "end": 8000}, {"start": 32000, "end": 40000}]

    monkeypatch.setattr("faster_whisper.vad.get_speech_timestamps", fake_vad)
    settings = Settings(
        whisper_model="sensevoice", whisper_language="auto",
        whisper_model_dir=str(tmp_path / "models"), whisper_cpu_threads=2,
    )
    engine = SenseVoiceEngine(settings, str(tmp_path / "data"))
    progress: list[float] = []
    result = engine.transcribe(str(wav), on_progress=lambda f, t: progress.append(f))

    assert FakeRecognizer.init_kwargs[0]["model"] == str(fake_sv / "model.int8.onnx")
    assert FakeRecognizer.init_kwargs[0]["tokens"] == str(fake_sv / "tokens.txt")
    assert FakeRecognizer.init_kwargs[0]["language"] == "auto"
    assert [(round(s.start, 2), round(s.end, 2), s.text) for s in result.segments] == [
        (0.0, 0.5, "你讲咩啊大声啲啊。"), (2.0, 2.5, "唔该晒。"),
    ]
    assert result.language == "yue"
    assert progress and progress[-1] == 1.0
    assert sensevoice_status(settings, str(tmp_path / "data"))["loaded"] is True

    sv.clear_model_cache()
    assert sensevoice_status(settings, str(tmp_path / "data"))["loaded"] is False


def test_engine_explicit_yue_language_and_skips_punctuation_only(tmp_path, monkeypatch, fake_sv):
    wav = tmp_path / "audio.wav"
    _write_wav(wav, 3.0)
    FakeRecognizer.texts = ["。", "我哋返屋企啦。"]

    def fake_vad(audio, options):
        return [{"start": 0, "end": 8000}, {"start": 32000, "end": 40000}]

    monkeypatch.setattr("faster_whisper.vad.get_speech_timestamps", fake_vad)
    settings = Settings(
        whisper_model="sensevoice", whisper_language="yue",
        whisper_model_dir=str(tmp_path / "models"),
    )
    result = SenseVoiceEngine(settings, str(tmp_path / "data")).transcribe(str(wav))
    assert FakeRecognizer.init_kwargs[0]["language"] == "yue"
    assert [s.text for s in result.segments] == ["我哋返屋企啦。"]
    assert result.language == "yue"


def test_prepare_sensevoice_downloads_missing_files(tmp_path, monkeypatch, fake_sv):
    model_dir = fake_sv
    (model_dir / "model.int8.onnx").unlink()
    (model_dir / "tokens.txt").unlink()
    calls: list[tuple[str, Path]] = []

    def fake_download(url: str, dest: Path, min_bytes: int, timeout: float):
        calls.append((url, dest))
        dest.write_bytes(b"0" * min_bytes)

    monkeypatch.setattr(sv, "_download_file", fake_download)
    settings = Settings(
        whisper_model="sensevoice", whisper_model_dir=str(tmp_path / "models"),
        whisper_local_only=False,
    )
    result = prepare_sensevoice(settings, str(tmp_path / "data"))
    assert result["ok"] is True
    assert len(calls) == 2
    assert calls[0][1].name == "model.int8.onnx"
    assert "model.int8.onnx" in calls[0][0]
