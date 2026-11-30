import json
from unittest.mock import Mock

import httpx
from openai import AsyncOpenAI
import pytest

from app.services import rag_engine


def test_model_override_is_isolated_from_runtime_configuration(monkeypatch):
    monkeypatch.setattr(rag_engine.settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(rag_engine.settings, "OPENAI_API_BASE", "https://api.siliconflow.cn/v1")
    monkeypatch.setattr(rag_engine.settings, "LLM_MODEL_NAME", "configured-model")
    monkeypatch.setattr(rag_engine.settings, "USE_MOCK_RAG", False)
    monkeypatch.setattr(rag_engine, "VectorStoreService", Mock())
    candidate = rag_engine.RAGEngine(model_name="candidate-model", max_retries=0)
    current = rag_engine.RAGEngine()
    assert candidate.llm.model_name == "candidate-model"
    assert candidate.llm.root_async_client.max_retries == 0
    assert current.llm.model_name == "configured-model"
    assert rag_engine.settings.LLM_MODEL_NAME == "configured-model"


@pytest.mark.asyncio
@pytest.mark.parametrize("enable_thinking", [None, False])
async def test_chat_stream_sends_explicit_thinking_mode(monkeypatch, enable_thinking):
    monkeypatch.setattr(rag_engine.settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(rag_engine.settings, "OPENAI_API_BASE", "https://api.siliconflow.cn/v1")
    monkeypatch.setattr(rag_engine.settings, "LLM_MODEL_NAME", "THUDM/GLM-Z1-9B-0414")
    monkeypatch.setattr(rag_engine.settings, "LLM_ENABLE_THINKING", enable_thinking)
    monkeypatch.setattr(rag_engine.settings, "USE_MOCK_RAG", False)
    monkeypatch.setattr(rag_engine, "VectorStoreService", Mock())

    def handle(request):
        payload = json.loads(request.content)
        assert payload["model"] == "THUDM/GLM-Z1-9B-0414"
        if enable_thinking is None:
            assert "enable_thinking" not in payload
        else:
            assert payload["enable_thinking"] is False
        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            text='data: {"choices":[{"index":0,"delta":{"role":"assistant","content":"正常回答"}}]}\n\ndata: [DONE]\n\n',
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http_client:
        client = AsyncOpenAI(
            api_key="test-key", base_url="https://api.siliconflow.cn/v1", http_client=http_client
        )
        engine = rag_engine.RAGEngine()
        engine.llm.async_client = client.chat.completions
        answer = "".join([chunk.content async for chunk in engine.llm.astream("你好")])
        assert answer == "正常回答"


@pytest.mark.asyncio
@pytest.mark.parametrize("base,limit_parameter", [
    ("https://api.siliconflow.cn/v1", "max_tokens"),
    ("https://api-st.siliconflow.cn/v1", "max_tokens"),
    ("https://api.openai.com/v1", "max_completion_tokens"),
])
async def test_demo_reply_limit_uses_the_provider_parameter(monkeypatch, base, limit_parameter):
    monkeypatch.setattr(rag_engine.settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(rag_engine.settings, "OPENAI_API_BASE", base)
    monkeypatch.setattr(rag_engine.settings, "LLM_MODEL_NAME", "THUDM/GLM-Z1-9B-0414")
    monkeypatch.setattr(rag_engine.settings, "DEMO_MODE", True)
    monkeypatch.setattr(rag_engine.settings, "DEMO_MAX_OUTPUT_TOKENS", 800)
    monkeypatch.setattr(rag_engine.settings, "USE_MOCK_RAG", False)
    monkeypatch.setattr(rag_engine, "VectorStoreService", Mock())

    def handle(request):
        payload = json.loads(request.content)
        assert payload[limit_parameter] == 800
        other = "max_completion_tokens" if limit_parameter == "max_tokens" else "max_tokens"
        assert other not in payload
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
            text='data: {"choices":[{"index":0,"delta":{"role":"assistant","content":"完整正文"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http_client:
        client = AsyncOpenAI(api_key="test-key", base_url=base, http_client=http_client)
        engine = rag_engine.RAGEngine()
        engine.llm.async_client = client.chat.completions
        answer = "".join([chunk.content async for chunk in engine.llm.astream("发布前检查什么？")])
        assert answer == "完整正文"
