import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.endpoints import regenerations
from app.core.config import settings
from app.core.database import Base
from app.models.conversation import Conversation, Message, MessageRegeneration, MessageTrace
from app.services.regeneration import recover_interrupted_regenerations, regeneration_context


@pytest.fixture
def saved_answer(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(regenerations, "SessionLocal", factory)
    with factory() as db:
        conversation = Conversation(title="可恢复的回答")
        db.add(conversation)
        db.flush()
        db.add(Message(conversation_id=conversation.id, role="user", content="发布前检查什么？"))
        answer = Message(conversation_id=conversation.id, role="assistant", content="原回答[1]",
                         sources=json.dumps([{"content": "原来源"}]),
                         trace=MessageTrace(data=json.dumps({"answer_mode": "knowledge", "total_ms": 10})))
        db.add(answer)
        db.commit()
        yield db, conversation.id, answer.id
    engine.dispose()


def install_stream(monkeypatch, chunks, exception=None):
    async def stream(query, *, chat_history, answer_mode):
        assert query == "发布前检查什么？"
        assert chat_history == []
        assert answer_mode == "knowledge"
        for chunk in chunks:
            yield chunk
        if exception:
            raise exception
    monkeypatch.setattr(regenerations, "RAGEngine", lambda: SimpleNamespace(astream_answer_generator=stream))


def original_unchanged(db, message_id):
    db.expire_all()
    answer = db.get(Message, message_id)
    assert answer.content == "原回答[1]"
    assert json.loads(answer.sources) == [{"content": "原来源"}]
    assert answer.metrics == {"answer_mode": "knowledge", "total_ms": 10}
    return answer


async def start(saved_answer):
    db, conversation_id, message_id = saved_answer
    return await regenerations.regenerate_answer(conversation_id, message_id, regenerations.RegenerateRequest(), db)


@pytest.mark.asyncio
async def test_replacement_commits_only_after_success(monkeypatch, saved_answer):
    db, conversation_id, message_id = saved_answer
    metrics = {"answer_mode": "knowledge", "total_ms": 30}
    install_stream(monkeypatch, [{"answer": "新"}, {"answer": "回答[1]"},
                                 {"sources": [{"content": "新来源"}]}, {"metrics": metrics}])
    response = await start(saved_answer)
    await response.body_iterator.__anext__()  # attempt acknowledgement
    await response.body_iterator.__anext__()  # partial new content
    original_unchanged(db, message_id)
    events = [json.loads(chunk.removeprefix("data: ")) async for chunk in response.body_iterator]
    assert events[-1]["done"] is True
    assert events[-1]["regeneration_state"] == "succeeded"
    assert events[-1]["message_id"] == message_id
    db.expire_all()
    answer = db.get(Message, message_id)
    assert answer.content == "新回答[1]"
    assert answer.metrics == metrics
    assert json.loads(answer.sources) == [{"content": "新来源"}]
    assert db.query(Message).filter_by(conversation_id=conversation_id).count() == 2
    assert answer.regeneration.status == "succeeded"
    assert answer.regeneration.active_slot is None


@pytest.mark.asyncio
@pytest.mark.parametrize("chunks,exception", [
    ([{"answer": "不完整的新回答"}, {"error": "上游故障"}], None),
    ([], None),
    ([{"answer": "不完整"}], RuntimeError("连接中断")),
])
async def test_failure_keeps_original_and_allows_retry(monkeypatch, saved_answer, chunks, exception):
    db, _, message_id = saved_answer
    install_stream(monkeypatch, chunks, exception)
    response = await start(saved_answer)
    events = [json.loads(chunk.removeprefix("data: ")) async for chunk in response.body_iterator]
    answer = original_unchanged(db, message_id)
    assert answer.regeneration.status == "failed"
    assert answer.regeneration.error
    assert events[-1]["regeneration_state"] == "failed"
    install_stream(monkeypatch, [{"answer": "重试成功"}])
    retry = await start(saved_answer)
    async for _ in retry.body_iterator:
        pass
    db.expire_all()
    assert db.get(Message, message_id).content == "重试成功"
    assert db.query(MessageRegeneration).count() == 2


@pytest.mark.asyncio
async def test_stop_keeps_original_and_records_interruption(monkeypatch, saved_answer):
    db, _, message_id = saved_answer
    install_stream(monkeypatch, [{"answer": "部分新回答"}, {"answer": "后续内容"}])
    response = await start(saved_answer)
    await response.body_iterator.__anext__()
    await response.body_iterator.__anext__()
    await response.body_iterator.aclose()
    answer = original_unchanged(db, message_id)
    assert answer.regeneration.status == "interrupted"
    assert answer.regeneration.active_slot is None


@pytest.mark.asyncio
async def test_duplicate_attempt_is_rejected_and_restart_recovers(monkeypatch, saved_answer):
    db, _, message_id = saved_answer
    response = await start(saved_answer)
    with pytest.raises(HTTPException) as caught:
        await start(saved_answer)
    assert caught.value.status_code == 409
    assert recover_interrupted_regenerations(db) == 1
    assert recover_interrupted_regenerations(db) == 0
    answer = original_unchanged(db, message_id)
    assert answer.regeneration.status == "interrupted"
    assert answer.regeneration.active_slot is None
    await response.body_iterator.aclose()


def test_context_excludes_current_question_and_future_messages(saved_answer):
    db, conversation_id, message_id = saved_answer
    question = Message(conversation_id=conversation_id, role="user", content="后续问题")
    db.add(question)
    db.flush()
    later = Message(conversation_id=conversation_id, role="assistant", content="后续回答")
    db.add(later)
    db.commit()
    context = regeneration_context(db, conversation_id, message_id)
    assert context["query"] == "发布前检查什么？"
    assert context["history"] == []
    assert regeneration_context(db, conversation_id, later.id)["history"] == [
        {"role": "user", "content": "发布前检查什么？"}, {"role": "assistant", "content": "原回答[1]"}]
    with pytest.raises(ValueError, match="只能"):
        regeneration_context(db, conversation_id, question.id)
    with pytest.raises(LookupError):
        regeneration_context(db, conversation_id, 9999)


@pytest.mark.asyncio
async def test_deleted_target_is_not_resurrected(monkeypatch, saved_answer):
    db, conversation_id, message_id = saved_answer
    install_stream(monkeypatch, [{"answer": "新版本"}])
    response = await start(saved_answer)
    await response.body_iterator.__anext__()
    db.delete(db.get(Message, message_id))
    db.commit()
    events = [json.loads(chunk.removeprefix("data: ")) async for chunk in response.body_iterator]
    assert events[-1]["regeneration_state"] == "failed"
    db.expire_all()
    assert db.get(Message, message_id) is None
    assert db.query(Message).filter_by(conversation_id=conversation_id).count() == 1
