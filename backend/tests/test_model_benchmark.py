import asyncio
from types import SimpleNamespace

import pytest

from benchmark_models import percentile, run_case, summarize


def test_latency_excludes_failed_and_truncated_calls_without_hiding_them():
    rows = [
        {"first_token_ms": 200, "total_ms": 300},
        {"first_token_ms": 400, "total_ms": 900},
        {"first_token_ms": None, "total_ms": 1, "error": "upstream failed"},
        {"first_token_ms": 1, "total_ms": 2, "truncated": True},
    ]
    stats = summarize(rows)
    assert stats["complete"] == 2
    assert stats["attempts"] == 4
    assert stats["failed"] == stats["truncated"] == 1
    assert stats["total_ms_median"] == 600
    assert stats["total_ms_p95"] == 900
    assert summarize(rows[2:])["first_token_ms_p95"] is None
    assert percentile([None, float("nan"), float("inf")], .95) is None


CASE = {"id": "test", "question": "问题", "category": "single", "split": "dev", "expected_sources": []}


def make_engine(stream):
    return SimpleNamespace(llm=SimpleNamespace(model_name="test-model", callbacks=None), astream_answer_generator=stream)


@pytest.mark.asyncio
async def test_partial_failure_is_preserved_but_not_counted_as_complete():
    async def stream(*args, **kwargs):
        yield {"answer": "部分内容"}
        yield {"error": "上游中断"}
    row = await run_case(make_engine(stream), CASE, 1, 1)
    assert row["answer"] == "部分内容"
    assert "上游中断" in row["error"]
    assert row["first_token_ms"] is not None
    assert summarize([row])["complete"] == 0


@pytest.mark.asyncio
async def test_timeout_cancels_pipeline_and_restores_callback_state():
    cancelled = []

    async def stream(*args, **kwargs):
        try:
            yield {"answer": "部分内容"}
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)

    engine = make_engine(stream)
    row = await run_case(engine, CASE, 1, .02)
    assert "已取消" in row["error"]
    assert cancelled == [True]
    assert engine.llm.callbacks is None
    assert summarize([row])["complete"] == 0


@pytest.mark.asyncio
async def test_status_and_sources_do_not_count_as_first_answer_token():
    async def stream(*args, **kwargs):
        yield {"status": "正在检索"}
        yield {"sources": []}
        yield {"metrics": {"finish_reason": "stop"}}
    row = await run_case(make_engine(stream), CASE, 1, 1)
    assert row["first_token_ms"] is None
    assert "缺少完整回答" in row["error"]


@pytest.mark.asyncio
async def test_nonempty_length_limited_answer_is_reported_as_truncated():
    async def stream(*args, **kwargs):
        yield {"answer": "达到长度限制"}
        yield {"metrics": {"finish_reason": "length"}}
    row = await run_case(make_engine(stream), CASE, 1, 1)
    assert row["truncated"] is True
    assert summarize([row])["complete"] == 0
