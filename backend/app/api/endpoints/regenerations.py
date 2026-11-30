import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.endpoints.conversations import format_chat_error
from app.core.database import get_db, SessionLocal
from app.core.demo import check_conversation_access, consume_demo_budget
from app.models.conversation import MessageRegeneration
from app.services.rag_engine import RAGEngine
from app.services.regeneration import finish_regeneration, regeneration_context

router = APIRouter()


class RegenerateRequest(BaseModel):
    answer_mode: Optional[Literal["auto", "knowledge"]] = None


@router.post("/{conversation_id}/messages/{message_id}/regenerate")
async def regenerate_answer(conversation_id: str, message_id: int, request: RegenerateRequest,
                            db: Session = Depends(get_db), http_request: Request = None):
    check_conversation_access(db, conversation_id, http_request)
    try:
        context = regeneration_context(db, conversation_id, message_id)
    except LookupError:
        raise HTTPException(404, "Message not found")
    except ValueError as error:
        raise HTTPException(409, str(error))
    mode = request.answer_mode or context["answer_mode"]
    attempt = MessageRegeneration(message_id=message_id, status="generating", answer_mode=mode, active_slot=1)
    db.add(attempt)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "这条回答正在重新生成，请等待完成或停止当前生成。")
    attempt_id = attempt.id
    consume_demo_budget(db, http_request, context["query"])
    db.commit()

    async def generate():
        answer, sources, metrics, error = "", [], None, None
        finalized = False

        def event(data):
            return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

        try:
            yield event({"regeneration_id": attempt_id, "regeneration_state": "generating",
                         "status": "正在重新生成，原回答已保留..."})
            try:
                engine = RAGEngine()
                async for chunk in engine.astream_answer_generator(context["query"], chat_history=context["history"], answer_mode=mode):
                    if chunk.get("error"):
                        error = format_chat_error(str(chunk["error"]))
                        break
                    if chunk.get("answer_reset"):
                        answer, sources = "", []
                    answer += chunk.get("answer", "")
                    if "sources" in chunk:
                        sources = chunk["sources"]
                    if "metrics" in chunk:
                        metrics = chunk["metrics"]
                    yield event(chunk)
                if not error and not answer.strip():
                    error = "模型未返回回答正文，请重新生成。"
            except Exception as exception:
                error = format_chat_error(str(exception))

            state = "failed" if error else "succeeded"
            with SessionLocal() as session:
                saved = finish_regeneration(session, attempt_id, state, answer=answer, sources=sources, metrics=metrics, error=error)
            finalized = True
            if not saved:
                error, state = "原回答已删除或本次生成已结束，新版本未替换。", "failed"
            if error:
                yield event({"error": error})
            yield event({"done": True, "message_id": message_id, "regeneration_id": attempt_id, "regeneration_state": state})
        finally:
            if not finalized:
                with SessionLocal() as session:
                    finish_regeneration(session, attempt_id, "interrupted", metrics=metrics,
                                        error="重新生成已中断，原回答已保留，可再次重试。")

    return StreamingResponse(generate(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no",
    })
