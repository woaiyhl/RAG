from types import SimpleNamespace
import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, AIMessageChunk

from app.core.config import settings
from app.services.answer_pipeline import collect_answer, retrieve_documents, stream_answer, INSUFFICIENT_EVIDENCE
from app.services.sources import source_list, cited_numbers


class FakeRetriever:
    def __init__(self, documents):
        self.documents = documents

    async def ainvoke(self, query):
        return self.documents


class FakeLLM:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.prompts = []

    async def ainvoke(self, messages):
        return AIMessage(content="Atlas 回滚流程")

    async def astream(self, messages):
        self.prompts.append(messages)
        yield AIMessageChunk(content=next(self.answers))


def make_engine(documents, answers):
    engine = SimpleNamespace(
        vector_store_service=SimpleNamespace(get_retriever=lambda **kwargs: FakeRetriever(documents)),
        rerank_service=SimpleNamespace(available=lambda: False), llm=FakeLLM(answers),
    )

    async def stream(query, **kwargs):
        async for event in stream_answer(engine, query, **kwargs):
            yield event

    engine.astream_answer_generator = stream
    return engine


@pytest.fixture(autouse=True)
def live_pipeline(monkeypatch):
    monkeypatch.setattr(settings, "USE_MOCK_RAG", False)


def test_numbering_and_chunk_identity_are_stable():
    documents = [Document(page_content="原文", metadata={"file_id": "1", "filename": "one.md", "page": 0})]
    first, second = source_list(documents), source_list(documents)
    assert first == second
    assert first[0]["citation_id"] == 1
    assert len(first[0]["chunk_id"]) == 20
    assert cited_numbers("内容[1]、[99]。`[2]`\n```python\nx = [3]\n```\n[4](https://example.org)") == [1, 99]


@pytest.mark.asyncio
async def test_async_evaluation_collects_the_same_stream_and_sources():
    document = Document(page_content="回滚后要验证健康接口。", metadata={"filename": "release.md"})
    engine = make_engine([document], ["验证健康接口。[1]", "验证健康接口。[1]"])
    events = [event async for event in stream_answer(engine, "如何回滚", answer_mode="knowledge")]
    result = await collect_answer(engine, "如何回滚", answer_mode="knowledge")
    assert result["result"] == "".join(event.get("answer", "") for event in events)
    assert result["sources"] == next(event["sources"] for event in events if "sources" in event)
    assert result["source_documents"][0].page_content == document.page_content
    assert result["metrics"]["source_type"] == "knowledge"
    assert result["metrics"]["time_to_first_token_ms"] is not None
    assert "[1] release.md" in engine.llm.prompts[-1][-1].content


@pytest.mark.asyncio
async def test_knowledge_mode_does_not_search_web_when_empty(monkeypatch):
    from app.services.web_search import WebSearchService

    async def forbidden(*args, **kwargs):
        raise AssertionError("knowledge mode must not search the web")

    monkeypatch.setattr(WebSearchService, "asearch", forbidden)
    engine = make_engine([], [])
    result = await collect_answer(engine, "未记录的信息", answer_mode="knowledge")
    assert result["result"] == INSUFFICIENT_EVIDENCE
    assert result["sources"] == []


@pytest.mark.asyncio
async def test_web_fallback_replaces_answer_and_its_citation_numbers(monkeypatch):
    from app.services.web_search import WebSearchService
    local = Document(page_content="本地记录", metadata={"filename": "local.md"})
    web = Document(page_content="网络资料", metadata={"type": "web_search", "title": "官方文档", "source": "https://example.org"})

    async def search(query):
        return [web]

    monkeypatch.setattr(WebSearchService, "asearch", search)
    engine = make_engine([local], [INSUFFICIENT_EVIDENCE, "依据网络资料回答。[1]"])
    result = await collect_answer(engine, "需要补充资料")
    assert result["result"] == "依据网络资料回答。[1]"
    assert result["sources"][0]["type"] == "web"
    assert result["metrics"]["source_type"] == "web"


@pytest.mark.asyncio
async def test_retrieval_deduplicates_without_mutating_cached_documents():
    document = Document(page_content="同一片段", metadata={"filename": "file.md"})
    engine = make_engine([document, document], [])
    result = await retrieve_documents(engine, "查询", strategy="hybrid")
    assert len(result) == 1
    assert result[0].metadata["retrieval_rank"] == 1
    assert "retrieval_rank" not in document.metadata
    with pytest.raises(RuntimeError, match="重排模型未启用"):
        await retrieve_documents(engine, "查询", strategy="hybrid_rerank")


@pytest.mark.asyncio
async def test_empty_answer_is_not_a_successful_evaluation_result():
    engine = make_engine([Document(page_content="片段")], [""])
    with pytest.raises(RuntimeError, match="未返回回答"):
        await collect_answer(engine, "问题", answer_mode="knowledge")


def test_failed_reranker_is_not_reported_as_a_reranked_result(monkeypatch):
    from app.services.rerank import RerankService
    service = RerankService()

    def fail(*args):
        raise ValueError("模型执行失败")

    monkeypatch.setattr(service, "model_loaded", True)
    monkeypatch.setattr(service, "model", SimpleNamespace(predict=fail))
    with pytest.raises(RuntimeError, match="重排执行失败"):
        service.rerank("问题", [Document(page_content="片段")])


@pytest.mark.asyncio
async def test_repeated_cumulative_provider_usage_is_counted_once_per_call():
    engine = make_engine([Document(page_content="依据")], [])

    async def chunks(messages):
        for content, output in [("答", 1), ("案", 2), ("[1]", 3)]:
            yield AIMessageChunk(content=content, usage_metadata={"input_tokens": 10, "output_tokens": output, "total_tokens": 10 + output})

    engine.llm.astream = chunks
    result = await collect_answer(engine, "问题", answer_mode="knowledge")
    assert result["metrics"]["input_tokens"] == 10
    assert result["metrics"]["output_tokens"] == 3


@pytest.mark.asyncio
async def test_answer_metrics_identify_the_model_that_actually_ran():
    engine = make_engine([Document(page_content="依据")], ["回答[1]"])
    engine.llm.model_name = "configured-model"
    result = await collect_answer(engine, "问题", answer_mode="knowledge")
    assert result["metrics"]["model"] == "configured-model"


@pytest.mark.asyncio
async def test_reasoning_budget_exhaustion_is_an_error_not_a_completed_answer():
    engine = make_engine([Document(page_content="检查清单")], [])

    async def chunks(messages):
        yield AIMessageChunk(content="", response_metadata={"finish_reason": "length"},
            usage_metadata={"input_tokens": 100, "output_tokens": 800, "total_tokens": 900})

    engine.llm.astream = chunks
    events = [event async for event in stream_answer(engine, "发布前检查", answer_mode="knowledge")]
    assert events[-1]["error"].startswith("模型在返回正文前达到生成上限")
    assert events[-2]["metrics"]["finish_reason"] == "length"
    assert not any(event.get("answer") for event in events)
    assert events[-2]["metrics"]["time_to_first_token_ms"] is None
