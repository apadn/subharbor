"""推理引擎抽象：转写器与翻译器。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable

ProgressCallback = Callable[[float, str], None]
AbortCheck = Callable[[], None]


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass
class TranscribeResult:
    segments: list[TranscriptSegment] = field(default_factory=list)
    language: str = ""
    language_probability: float = 0.0


class TranslatorError(Exception):
    """翻译服务不可用、超时或返回异常。"""


class TranslationFormatError(TranslatorError):
    """模型输出与输入行数/编号不匹配。"""


class Transcriber(ABC):
    name: str = "transcriber"

    @abstractmethod
    def transcribe(
        self,
        audio_path: str,
        *,
        on_progress: ProgressCallback | None = None,
        abort_check: AbortCheck | None = None,
    ) -> TranscribeResult:
        raise NotImplementedError


class Translator(ABC):
    name: str = "translator"

    @abstractmethod
    def translate(self, texts: list[str], *, target: str, hint: str = "") -> list[str]:
        raise NotImplementedError

    def test(self, text: str, *, target: str, hint: str = "") -> str:
        result = self.translate([text], target=target, hint=hint)
        if len(result) != 1:
            raise TranslationFormatError("测试翻译返回行数不正确")
        return result[0]
