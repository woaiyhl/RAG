"""Commit a replacement only after generation succeeds; keep the original on failure."""
from datetime import datetime
import json

from app.models.conversation import Conversation, Message, MessageRegeneration, MessageTrace
from app.services.conversation_service import ConversationService


def regeneration_context(db, conversation_id, message_id):
    messages = ConversationService().get_messages(db, conversation_id)
    index = next((index for index, message in enumerate(messages) if message.id == message_id), None)
    if index is None:
        raise LookupError("Message not found")
    target = messages[index]
    if target.role != "assistant":
        raise ValueError("只能重新生成助手回答。")
    user_index = next((i for i in range(index - 1, -1, -1) if messages[i].role == "user"), None)
    if user_index is None:
        raise ValueError("找不到这条回答对应的问题。")
    history = [{"role": message.role, "content": message.content} for message in messages[:user_index]
               if message.content and not (message.role == "assistant" and message.content.startswith("❌ 错误："))]
    return {"query": messages[user_index].content, "history": history,
            "answer_mode": (target.metrics or {}).get("answer_mode", "auto")}


def finish_regeneration(db, attempt_id, status, *, answer=None, sources=None, metrics=None, error=None):
    attempt = db.get(MessageRegeneration, attempt_id)
    if attempt is None or attempt.status != "generating":
        return False
    if status == "succeeded":
        target = db.get(Message, attempt.message_id)
        if target is None:
            return False
        target.content = answer
        target.sources = json.dumps(sources, ensure_ascii=False) if sources else None
        if metrics is not None:
            if target.trace is None:
                target.trace = MessageTrace(data=json.dumps(metrics, ensure_ascii=False))
            else:
                target.trace.data = json.dumps(metrics, ensure_ascii=False)
        else:
            target.trace = None
        conversation = db.get(Conversation, target.conversation_id)
        if conversation:
            conversation.updated_at = datetime.utcnow()
    attempt.status = status
    attempt.active_slot = None
    attempt.error = error
    attempt.finished_at = datetime.utcnow()
    attempt.metrics_data = json.dumps(metrics, ensure_ascii=False) if metrics is not None else None
    db.commit()
    return True


def recover_interrupted_regenerations(db):
    count = db.query(MessageRegeneration).filter_by(status="generating").update({
        "status": "interrupted", "active_slot": None, "finished_at": datetime.utcnow(),
        "error": "服务重启导致重新生成中断，原回答已保留，可再次重试。",
    }, synchronize_session=False)
    db.commit()
    return count
