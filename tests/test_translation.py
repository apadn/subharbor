"""翻译输出解析、批量切分、提示词与本地 HTTP 适配器测试。"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.engines.base import TranslationFormatError, TranslatorError  # noqa: E402
from app.engines.translator import (  # noqa: E402
    LlamaCppTranslator, OllamaTranslator, build_messages, check_translator,
    list_translator_models, parse_translations,
)
from app.pipeline import make_batches, translation_cache_key  # noqa: E402


class TestParseTranslations:
    def test_numbered_lines(self):
        out = parse_translations("1. 你好\n2. 世界\n3. 早上好", 3)
        assert out == ["你好", "世界", "早上好"]

    def test_brackets_and_cjk_separators_and_fences(self):
        content = "```\n[1] 第一句\n2、第二句\n3：第三句\n```"
        assert parse_translations(content, 3) == ["第一句", "第二句", "第三句"]

    def test_no_space_after_dot(self):
        assert parse_translations("1.你好\n2.世界", 2) == ["你好", "世界"]

    def test_prefix_noise_removed(self):
        assert parse_translations("1. 译文：你好", 1) == ["你好"]

    def test_positional_fallback(self):
        assert parse_translations("你好\n世界", 2) == ["你好", "世界"]

    def test_out_of_order_numbering_mapped(self):
        assert parse_translations("2. 世界\n1. 你好", 2) == ["你好", "世界"]

    def test_mismatch_raises(self):
        with pytest.raises(TranslationFormatError):
            parse_translations("1. 你好\n2. 世界", 3)

    def test_duplicate_numbering_falls_short(self):
        with pytest.raises(TranslationFormatError):
            parse_translations("1. 你好\n1. 你好", 2)

    def test_empty_translation_raises(self):
        with pytest.raises(TranslationFormatError):
            parse_translations("1. 你好\n2. ", 2)

    def test_preamble_breaks_positional(self):
        with pytest.raises(TranslationFormatError):
            parse_translations("以下是翻译：\n你好\n世界", 2)


class TestBatchesAndPrompts:
    def test_batches_respect_count_and_chars(self):
        texts = ["a" * 5, "b" * 5, "c" * 5, "d" * 5, "e" * 5]
        assert make_batches(texts, 2, 1000) == [[0, 1], [2, 3], [4]]
        assert make_batches(texts, 10, 12) == [[0, 1], [2, 3], [4]]
        # 单条超长文本独占一批，不丢内容
        long_text = "x" * 50
        assert make_batches(["short", long_text, "short"], 10, 20) == [[0], [1], [2]]

    def test_empty_texts(self):
        assert make_batches([], 5, 100) == []

    def test_build_messages(self):
        msgs = build_messages(["Hello", "World"], "简体中文", "术语：NAS 保持 NAS")
        assert msgs[0]["role"] == "system" and "简体中文" in msgs[0]["content"]
        assert "术语：NAS 保持 NAS" in msgs[0]["content"]
        assert msgs[1]["content"] == "1. Hello\n2. World"

    def test_cache_key_sensitive_to_model_target_hint(self):
        base = Settings()
        key = translation_cache_key(base, "hello")
        assert key == translation_cache_key(Settings(), "hello")
        assert key != translation_cache_key(base.model_copy(update={"translator_model": "qwen3:1.7b"}), "hello")
        assert key != translation_cache_key(base.model_copy(update={"translate_target": "繁体中文"}), "hello")
        assert key != translation_cache_key(base.model_copy(update={"translate_hint": "风格幽默"}), "hello")
        assert key != translation_cache_key(base, "hello!")
        # 粤语追加提示词后缓存键必须与原提示区分
        assert key != translation_cache_key(base, "hello", "粤语口语转书面语")


class _MockLLMHandler(BaseHTTPRequestHandler):
    routes: dict = {}
    requests: list = []

    def log_message(self, *args):  # noqa: D401
        return

    def _send(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        route = self.routes.get(("GET", self.path))
        if route is None:
            self._send(404, {"error": "not found"})
            return
        self._send(route[0], route[1])

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except ValueError:
            payload = {}
        self.requests.append((self.path, payload))
        route = self.routes.get(("POST", self.path))
        if route is None:
            self._send(404, {"error": "model not found"})
            return
        status, data = route
        if callable(data):
            data = data(payload)
        self._send(status, data)


@pytest.fixture
def mock_llm():
    requests: list = []
    routes: dict = {}

    handler = type("Handler", (_MockLLMHandler,), {"routes": routes, "requests": requests})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield {"url": f"http://127.0.0.1:{port}", "routes": routes, "requests": requests}
    server.shutdown()
    server.server_close()


def _ollama_reply(lines: list[str]):
    def respond(payload):
        user = payload["messages"][-1]["content"].splitlines()
        content = "\n".join(f"{i + 1}. 译:{u.split('. ', 1)[1]}" for i, u in enumerate(user))
        return {"model": payload["model"], "message": {"role": "assistant", "content": content}, "done": True}
    return respond


class TestHttpAdapters:
    def test_ollama_translate_payload_and_parse(self, mock_llm):
        mock_llm["routes"][("POST", "/api/chat")] = (200, _ollama_reply([]))
        tr = OllamaTranslator(mock_llm["url"] + "/", "qwen2.5:1.5b-instruct", timeout=5, num_ctx=2048, temperature=0.1)
        out = tr.translate(["Hello world", "Good morning"], target="简体中文", hint="术语：NAS")
        assert out == ["译:Hello world", "译:Good morning"]
        path, payload = mock_llm["requests"][0]
        assert path == "/api/chat"
        assert payload["model"] == "qwen2.5:1.5b-instruct"
        assert payload["stream"] is False
        assert payload["options"]["num_ctx"] == 2048
        assert payload["options"]["temperature"] == 0.1
        assert payload["options"]["num_predict"] >= 128
        assert payload["messages"][0]["role"] == "system"
        assert payload["messages"][1]["content"] == "1. Hello world\n2. Good morning"

    def test_ollama_missing_model_reports_pull_hint(self, mock_llm):
        # 未注册 /api/chat 路由 → 404
        tr = OllamaTranslator(mock_llm["url"], "qwen2.5:1.5b-instruct", timeout=5, num_ctx=2048, temperature=0.1)
        with pytest.raises(TranslatorError) as exc:
            tr.translate(["Hello"], target="简体中文")
        assert "404" in str(exc.value) and "模型" in str(exc.value)

    def test_llamacpp_translate_payload(self, mock_llm):
        def respond(payload):
            lines = payload["messages"][-1]["content"].splitlines()
            content = "\n".join(f"{i + 1}. 中:{line.split('. ', 1)[1]}" for i, line in enumerate(lines))
            return {"choices": [{"message": {"role": "assistant", "content": content}}]}
        mock_llm["routes"][("POST", "/v1/chat/completions")] = (200, respond)
        tr = LlamaCppTranslator(mock_llm["url"] + "/v1", "qwen.gguf", timeout=5, temperature=0.3)
        out = tr.translate(["One", "Two"], target="繁体中文")
        assert out == ["中:One", "中:Two"]
        path, payload = mock_llm["requests"][0]
        assert path == "/v1/chat/completions"
        assert payload["model"] == "qwen.gguf" and payload["temperature"] == 0.3 and payload["stream"] is False
        assert payload["max_tokens"] >= 128

    def test_llamacpp_gateway_error_is_reported(self, mock_llm):
        mock_llm["routes"][("POST", "/v1/chat/completions")] = (503, {"error": {"message": "Loading model"}})
        tr = LlamaCppTranslator(mock_llm["url"], "qwen.gguf", timeout=5, temperature=0.2)
        with pytest.raises(TranslatorError) as exc:
            tr.translate(["Hello"], target="简体中文")
        assert "503" in str(exc.value) and "Loading model" in str(exc.value)

    def test_connection_refused_reports_error(self):
        tr = OllamaTranslator("http://127.0.0.1:9", "qwen", timeout=1, num_ctx=1024, temperature=0.1)
        with pytest.raises(TranslatorError) as exc:
            tr.translate(["Hello"], target="简体中文")
        assert "无法连接" in str(exc.value)

    def test_check_ollama_status_installed_and_missing(self, mock_llm):
        mock_llm["routes"][("GET", "/api/tags")] = (200, {"models": [{"name": "qwen2.5:1.5b-instruct"}, {"name": "llama3:8b"}]})
        mock_llm["routes"][("GET", "/api/version")] = (200, {"version": "0.5.7"})
        settings = Settings(translator_backend="ollama", translator_base_url=mock_llm["url"], translator_model="qwen2.5:1.5b-instruct")
        status = check_translator(settings)
        assert status["ok"] and status["model_installed"] and "已就绪" in status["detail"]
        assert "qwen2.5:1.5b-instruct" in status["models"]

        missing = check_translator(settings.model_copy(update={"translator_model": "qwen3:8b"}))
        assert missing["ok"] and not missing["model_installed"]
        assert "ollama pull qwen3:8b" in missing["detail"]

    def test_check_llamacpp_status(self, mock_llm):
        mock_llm["routes"][("GET", "/health")] = (200, {"status": "ok"})
        mock_llm["routes"][("GET", "/v1/models")] = (200, {"data": [{"id": "qwen.gguf"}]})
        settings = Settings(translator_backend="llamacpp", translator_base_url=mock_llm["url"], translator_model="qwen.gguf")
        status = check_translator(settings)
        assert status["ok"] and status["model_installed"] and status["models"] == ["qwen.gguf"]

    def test_check_unreachable_and_none(self):
        down = check_translator(Settings(translator_backend="ollama", translator_base_url="http://127.0.0.1:9", translator_model="qwen"), timeout=1)
        assert down["ok"] is False and down["detail"]
        none = check_translator(Settings(translator_backend="none"))
        assert none["ok"] is True and "未启用翻译" in none["detail"]


class TestListTranslatorModels:
    def test_ollama_models(self, mock_llm):
        mock_llm["routes"][("GET", "/api/tags")] = (
            200, {"models": [{"name": "qwen2.5:1.5b-instruct"}, {"name": "qwen3:1.7b"}]}
        )
        res = list_translator_models("ollama", mock_llm["url"] + "/")
        assert res["ok"] is True
        assert res["models"] == ["qwen2.5:1.5b-instruct", "qwen3:1.7b"]
        assert "2" in res["detail"]

    def test_ollama_empty_and_http_error(self, mock_llm):
        mock_llm["routes"][("GET", "/api/tags")] = (200, {"models": []})
        res = list_translator_models("ollama", mock_llm["url"])
        assert res["ok"] is True and res["models"] == []
        assert "还没有安装模型" in res["detail"]
        mock_llm["routes"][("GET", "/api/tags")] = (500, {"error": "boom"})
        bad = list_translator_models("ollama", mock_llm["url"])
        assert bad["ok"] is False and "500" in bad["detail"]

    def test_llamacpp_models_and_errors(self, mock_llm):
        mock_llm["routes"][("GET", "/v1/models")] = (200, {"data": [{"id": "qwen.gguf"}]})
        res = list_translator_models("llamacpp", mock_llm["url"] + "/v1")
        assert res["ok"] is True and res["models"] == ["qwen.gguf"]
        unreachable = list_translator_models("llamacpp", "http://127.0.0.1:9", timeout=1)
        assert unreachable["ok"] is False and "无法连接" in unreachable["detail"]
        assert list_translator_models("none", mock_llm["url"])["ok"] is False
        assert list_translator_models("ollama", "ftp://example")["ok"] is False

    def test_api_models_endpoint(self, client, mock_llm):
        mock_llm["routes"][("GET", "/api/tags")] = (200, {"models": [{"name": "qwen2.5:1.5b-instruct"}]})
        resp = client.post(
            "/api/engines/translator/models", json={"backend": "ollama", "base_url": mock_llm["url"]}
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["ok"] is True and body["models"] == ["qwen2.5:1.5b-instruct"]
