"""引擎工厂导出。"""

from .base import (
    AbortCheck,
    ProgressCallback,
    Transcriber,
    TranscribeResult,
    TranscriptSegment,
    TranslationFormatError,
    Translator,
    TranslatorError,
)
from .translator import (
    LlamaCppTranslator,
    NoopTranslator,
    OllamaTranslator,
    build_messages,
    build_translator,
    check_translator,
    list_translator_models,
    parse_translations,
)
from .sensevoice import SenseVoiceEngine, is_sensevoice_model
from .whisper import (
    WhisperConfig,
    WhisperEngine,
    clear_model_cache,
    config_from_settings,
    is_model_loaded,
    is_model_present,
    prepare_whisper,
    whisper_status,
)


def build_transcriber(settings, data_dir: str):
    if is_sensevoice_model(settings.whisper_model):
        return SenseVoiceEngine(settings, data_dir)
    return WhisperEngine(config_from_settings(settings, data_dir))


__all__ = [
    "AbortCheck", "ProgressCallback", "Transcriber", "TranscribeResult", "TranscriptSegment",
    "TranslationFormatError", "Translator", "TranslatorError", "build_transcriber",
    "build_translator", "check_translator", "list_translator_models", "build_messages", "parse_translations",
    "OllamaTranslator", "LlamaCppTranslator", "NoopTranslator", "WhisperConfig", "WhisperEngine",
    "SenseVoiceEngine",
    "clear_model_cache", "config_from_settings", "is_model_loaded", "is_model_present",
    "prepare_whisper", "whisper_status",
]
