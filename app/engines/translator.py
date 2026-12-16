"""本地翻译引擎：Ollama 原生 API 与 llama.cpp（OpenAI 兼容）API。"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

import httpx

from ..config import Settings
from ..subtitle import clean_line, strip_translation_noise
from .base import TranslationFormatError, Translator, TranslatorError

log = logging.getLogger("subharbor.translator")


def build_system_prompt(target: str, hint: str = "") -> str:
    prompt = (
        f"你是专业的影视字幕翻译引擎。把用户给出的每一行台词翻译成{target}。\n"
        "规则：\n"
        "1. 输入每行以「编号. 」开头，输出必须保持相同编号和行数，每行格式为「编号. 译文」。\n"
        "2. 只输出译文行，不要输出原文、解释、备注、空行或 Markdown 代码块。\n"
        "3. 译文简洁自然、口语化，符合字幕阅读习惯；一行对应一行，不合并、不拆分。\n"
        "4. 人名、地名、品牌等专有名词使用通行译法。"
    )
    hint = (hint or "").strip()
    if hint:
        prompt += f"\n5. 术语表与风格要求（优先遵守）：{hint}"
    return prompt


def build_user_prompt(texts: list[str]) -> str:
    return "\n".join(f"{i + 1}. {clean_line(t)}" for i, t in enumerate(texts))


def build_messages(texts: list[str], target: str, hint: str = "") -> list[dict[str, str]]:
    return [
        {"role": "system", "content": build_system_prompt(target, hint)},
        {"role": "user", "content": build_user_prompt(texts)},
    ]


_STRICT_NUMBERED = re.compile(r"^\s*(?:\[\s*(\d+)\s*\]|(\d+)\s*[\.、:：\)）])\s+(.*\S)\s*$")
_CJK_SEP_NUMBERED = re.compile(r"^\s*(\d+)\s*[、:：\)）]\s*(.*\S)\s*$")
_RELAXED_NUMBERED = re.compile(r"^\s*(?:\[\s*(\d+)\s*\]|(\d+)\s*[\.、:：\)）])\s*(.*\S)\s*$")


def _strip_fences(content: str) -> list[str]:
    lines = []
    for raw in (content or "").replace("\r\n", "\n").split("\n"):
        stripped = raw.strip()
        if stripped.startswith("```"):
            continue
        if stripped:
            lines.append(stripped)
    return lines


def parse_translations(content: str, expected: int) -> list[str]:
    """解析模型输出，返回与输入等长的译文列表。"""
    if expected <= 0:
        return []
    lines = _strip_fences(content)

    def collect(pattern: re.Pattern) -> dict[int, str]:
        found: dict[int, str] = {}
        for line in lines:
            m = pattern.match(line)
            if not m:
                continue
            idx_raw = next((g for g in m.groups()[:-1] if g is not None), None)
            text = m.groups()[-1]
            if idx_raw is None:
                continue
            idx = int(idx_raw)
            if 1 <= idx <= expected and idx not in found:
                found[idx] = strip_translation_noise(text)
        return found

    numbered = collect(_STRICT_NUMBERED)
    if len(numbered) < expected:
        extra = collect(_CJK_SEP_NUMBERED)
        for k, v in extra.items():
            numbered.setdefault(k, v)
    if len(numbered) < expected:
        extra = collect(_RELAXED_NUMBERED)
        for k, v in extra.items():
            numbered.setdefault(k, v)

    if len(numbered) == expected and all(i in numbered for i in range(1, expected + 1)):
        result = [numbered[i] for i in range(1, expected + 1)]
        if all(result):
            return result
        raise TranslationFormatError("模型输出包含空的译文行")

    # 位置回退：没有编号但行数刚好一致
    if not numbered and len(lines) == expected:
        result = [strip_translation_noise(line) for line in lines]
        if all(result):
            return result
        raise TranslationFormatError("模型输出包含空的译文行")

    raise TranslationFormatError(
        f"译文行数不匹配：期望 {expected} 行，解析到 {len(numbered)} 行编号译文"
    )


def _api_root(base_url: str) -> str:
    root = base_url.strip().rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3].rstrip("/")
    return root


def _error_snippet(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                err = err.get("message")
            if err:
                return str(err)[:300]
    except ValueError:
        pass
    return response.text.strip().replace("\n", " ")[:300]


def _post_json(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=5.0)) as client:
            resp = client.post(url, json=payload)
    except httpx.TimeoutException as exc:
        raise TranslatorError(f"翻译服务响应超时（{int(timeout)} 秒）") from exc
    except httpx.HTTPError as exc:
        raise TranslatorError(f"无法连接翻译服务：{exc}") from exc
    if resp.status_code >= 400:
        snippet = _error_snippet(resp)
        msg = f"翻译服务返回 {resp.status_code}：{snippet}"
        if resp.status_code == 404:
            msg += "（请确认模型已拉取/加载）"
        raise TranslatorError(msg)
    try:
        data = resp.json()
    except ValueError as exc:
        raise TranslatorError("翻译服务返回了无法解析的内容") from exc
    if not isinstance(data, dict):
        raise TranslatorError("翻译服务返回格式异常")
    return data


class OllamaTranslator(Translator):
    name = "ollama"

    def __init__(self, base_url: str, model: str, *, timeout: float, num_ctx: int, temperature: float):
        self.base_url = _api_root(base_url)
        self.model = model.strip()
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.temperature = temperature

    def translate(self, texts: list[str], *, target: str, hint: str = "") -> list[str]:
        if not texts:
            return []
        max_tokens = max(128, min(2048, len(texts) * 160))
        payload = {
            "model": self.model,
            "messages": build_messages(texts, target, hint),
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": self.temperature,
                "num_ctx": self.num_ctx,
                "num_predict": max_tokens,
            },
        }
        data = _post_json(f"{self.base_url}/api/chat", payload, self.timeout)
        message = data.get("message")
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not content:
            raise TranslatorError("Ollama 返回了空内容")
        return parse_translations(str(content), len(texts))


class LlamaCppTranslator(Translator):
    name = "llamacpp"

    def __init__(self, base_url: str, model: str, *, timeout: float, temperature: float):
        self.base_url = _api_root(base_url)
        self.model = model.strip() or "default"
        self.timeout = timeout
        self.temperature = temperature

    def translate(self, texts: list[str], *, target: str, hint: str = "") -> list[str]:
        if not texts:
            return []
        max_tokens = max(128, min(2048, len(texts) * 160))
        payload = {
            "model": self.model,
            "messages": build_messages(texts, target, hint),
            "temperature": self.temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        data = _post_json(f"{self.base_url}/v1/chat/completions", payload, self.timeout)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise TranslatorError("llama.cpp 返回内容缺少 choices")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not content:
            raise TranslatorError("llama.cpp 返回了空内容")
        return parse_translations(str(content), len(texts))


class NoopTranslator(Translator):
    name = "none"

    def translate(self, texts: list[str], *, target: str, hint: str = "") -> list[str]:
        return [clean_line(t) for t in texts]


def build_translator(settings: Settings) -> Translator:
    backend = settings.translator_backend
    if backend == "none":
        return NoopTranslator()
    if backend == "llamacpp":
        return LlamaCppTranslator(
            settings.translator_base_url,
            settings.translator_model,
            timeout=float(settings.translator_timeout_seconds),
            temperature=settings.translator_temperature,
        )
    return OllamaTranslator(
        settings.translator_base_url,
        settings.translator_model,
        timeout=float(settings.translator_timeout_seconds),
        num_ctx=settings.translator_num_ctx,
        temperature=settings.translator_temperature,
    )


def _ollama_model_matches(installed: str, wanted: str) -> bool:
    wanted = wanted.strip()
    if installed == wanted:
        return True
    if ":" not in wanted and installed == wanted + ":latest":
        return True
    return False


def check_translator(settings: Settings, timeout: float = 4.0) -> dict[str, Any]:
    """探测翻译服务可达性与模型是否就绪。"""
    backend = settings.translator_backend
    result: dict[str, Any] = {
        "backend": backend,
        "base_url": settings.translator_base_url,
        "model": settings.translator_model,
        "ok": False,
        "detail": "",
        "models": [],
        "model_installed": False,
        "latency_ms": None,
    }
    if backend == "none":
        result.update(ok=True, detail="未启用翻译，将直接输出识别出的原文")
        return result
    base = _api_root(settings.translator_base_url)
    started = time.monotonic()
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=2.5)) as client:
            if backend == "ollama":
                tags = client.get(f"{base}/api/tags")
                if tags.status_code >= 400:
                    result["detail"] = f"Ollama 返回 {tags.status_code}：{_error_snippet(tags)}"
                    return result
                models = [str(m.get("name", "")) for m in tags.json().get("models", []) if isinstance(m, dict)]
                result["models"] = [m for m in models if m]
                result["model_installed"] = any(
                    _ollama_model_matches(m, settings.translator_model) for m in result["models"]
                )
                version = ""
                try:
                    v = client.get(f"{base}/api/version")
                    if v.status_code == 200:
                        version = str(v.json().get("version", ""))
                except (httpx.HTTPError, ValueError):
                    pass
                result["ok"] = True
                result["latency_ms"] = round((time.monotonic() - started) * 1000, 1)
                if result["model_installed"]:
                    result["detail"] = f"Ollama {version} 已连接，模型 {settings.translator_model} 已就绪".strip()
                else:
                    result["detail"] = (
                        f"Ollama {version} 已连接，但未找到模型 {settings.translator_model}，"
                        f"请执行 ollama pull {settings.translator_model}".strip()
                    )
                return result
            # llama.cpp server
            health = client.get(f"{base}/health")
            if health.status_code >= 400:
                result["detail"] = f"llama.cpp 返回 {health.status_code}：{_error_snippet(health)}"
                return result
            models: list[str] = []
            try:
                listing = client.get(f"{base}/v1/models")
                if listing.status_code == 200:
                    models = [str(m.get("id", "")) for m in listing.json().get("data", []) if isinstance(m, dict)]
            except (httpx.HTTPError, ValueError):
                pass
            result["models"] = [m for m in models if m]
            result["ok"] = True
            result["latency_ms"] = round((time.monotonic() - started) * 1000, 1)
            result["model_installed"] = bool(models) or health.json().get("status") == "ok"
            result["detail"] = "llama.cpp server 已连接" if models else "llama.cpp server 已连接（模型列表为空，将按配置的模型名调用）"
            return result
    except httpx.TimeoutException:
        result["detail"] = "连接超时，请检查服务地址和端口"
    except httpx.HTTPError as exc:
        result["detail"] = f"无法连接：{exc}"
    except ValueError:
        result["detail"] = "服务返回内容无法解析"
    return result


def list_translator_models(backend: str, base_url: str, timeout: float = 4.0) -> dict[str, Any]:
    """探测翻译服务并返回可选的本地模型名称。"""
    backend = (backend or "").strip().lower()
    url = (base_url or "").strip()
    result: dict[str, Any] = {
        "ok": False, "backend": backend, "base_url": _api_root(url) if url else url,
        "models": [], "detail": "",
    }
    if backend not in ("ollama", "llamacpp"):
        result["detail"] = "不支持的翻译后端"
        return result
    base = _api_root(url)
    if not (base.startswith("http://") or base.startswith("https://")):
        result["detail"] = "服务地址必须以 http:// 或 https:// 开头"
        return result
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=2.5)) as client:
            if backend == "ollama":
                resp = client.get(f"{base}/api/tags")
                if resp.status_code >= 400:
                    result["detail"] = f"Ollama 返回 {resp.status_code}：{_error_snippet(resp)}"
                    return result
                data = resp.json()
                models = [
                    str(m.get("name", "")).strip()
                    for m in (data.get("models") or []) if isinstance(m, dict)
                ]
                result["models"] = [m for m in models if m]
                result["ok"] = True
                result["detail"] = (
                    f"检测到 {len(result['models'])} 个模型" if result["models"]
                    else "Ollama 已连接，但还没有安装模型"
                )
                return result
            resp = client.get(f"{base}/v1/models")
            if resp.status_code >= 400:
                result["detail"] = f"llama.cpp 返回 {resp.status_code}：{_error_snippet(resp)}"
                return result
            data = resp.json()
            models = [
                str(m.get("id", "")).strip()
                for m in (data.get("data") or []) if isinstance(m, dict)
            ]
            result["models"] = [m for m in models if m]
            result["ok"] = True
            result["detail"] = (
                f"检测到 {len(result['models'])} 个模型" if result["models"]
                else "llama.cpp 已连接，但服务未返回模型列表"
            )
            return result
    except httpx.TimeoutException:
        result["detail"] = "连接超时，请检查服务地址和端口"
    except httpx.HTTPError as exc:
        result["detail"] = f"无法连接：{exc}"
    except (ValueError, AttributeError):
        result["detail"] = "服务返回内容无法解析"
    return result
