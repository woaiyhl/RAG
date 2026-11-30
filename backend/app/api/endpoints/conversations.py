from fastapi import APIRouter, Depends, HTTPException, Request
from app.core.demo import demo_visitor, check_conversation_access, consume_demo_budget
from sqlalchemy.orm import Session
from app.core.database import get_db, SessionLocal
from app.services.conversation_service import ConversationService
from app.schemas.conversation import Conversation, ConversationCreate, ConversationDetail, MessageCreate
from app.services.rag_engine import RAGEngine
from fastapi.responses import StreamingResponse
from fastapi.concurrency import run_in_threadpool
from typing import List, Literal
import json
import logging
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter()
conversation_service = ConversationService()

def format_chat_error(error: str) -> str:
    if "billing_not_active" in error:
        return "当前 OpenAI 账户尚未激活 API 计费，无法生成回答。请检查 OpenAI 平台的计费设置后重新生成。"
    return error

class ChatRequest(BaseModel):
    query: str
    answer_mode: Literal["auto", "knowledge"] = "auto"

@router.get("/", response_model=List[Conversation])
def read_conversations(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    request: Request = None,
):
    return conversation_service.get_conversations(db, skip=skip, limit=limit, visitor_id=demo_visitor(request))

@router.post("/", response_model=Conversation)
def create_conversation(
    conversation: ConversationCreate,
    db: Session = Depends(get_db),
    request: Request = None,
):
    return conversation_service.create_conversation(db, conversation, visitor_id=demo_visitor(request))

@router.get("/{conversation_id}", response_model=ConversationDetail)
def read_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    request: Request = None,
):
    check_conversation_access(db, conversation_id, request)
    db_conversation = conversation_service.get_conversation(db, conversation_id)
    if db_conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    # Ensure messages are loaded
    messages = conversation_service.get_messages(db, conversation_id)
    db_conversation.messages = messages
    return db_conversation

@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    request: Request = None,
):
    check_conversation_access(db, conversation_id, request)
    success = conversation_service.delete_conversation(db, conversation_id)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}

@router.delete("/{conversation_id}/messages/{message_id}")
def delete_message(
    conversation_id: str,
    message_id: int,
    db: Session = Depends(get_db),
    request: Request = None,
):
    check_conversation_access(db, conversation_id, request)
    success = conversation_service.delete_message(db, conversation_id, message_id)
    if not success:
        raise HTTPException(status_code=404, detail="Message not found")
    return {"ok": True}

@router.post("/{conversation_id}/chat")
async def chat_stream(
    conversation_id: str,
    request: ChatRequest,
    db: Session = Depends(get_db),
    http_request: Request = None,
):
    check_conversation_access(db, conversation_id, http_request)
    consume_demo_budget(db, http_request, request.query)
    # 1. Check conversation exists
    conversation = conversation_service.get_conversation(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # 2. Save User Message
    user_msg = MessageCreate(role="user", content=request.query)
    db_user_msg = conversation_service.add_message(db, conversation_id, user_msg)
    user_msg_id = db_user_msg.id

    # 3. Get Chat History for RAG context
    # Fetch all previous messages (excluding the one we just added)
    db_messages = conversation_service.get_messages(db, conversation_id)
    # Convert to list of dicts
    chat_history = []
    # We want messages BEFORE the current query.
    # Since we just added the user message, it should be the last one (or close to last).
    # We can just iterate and exclude the current one by ID, or just take all except the last one.
    # Assuming get_messages returns ordered list.
    for msg in db_messages:
        if msg.id != user_msg_id and msg.content and not (
            msg.role == "assistant" and msg.content.startswith("❌ 错误：")
        ):
            chat_history.append({"role": msg.role, "content": msg.content})

    # 4. Stream Response
    async def generate():
        full_answer = ""
        sources = []
        metrics = None
        is_saved = False

        def append_error(error: str) -> str:
            nonlocal full_answer
            error = format_chat_error(error)
            full_answer += ("\n\n" if full_answer else "") + f"❌ 错误：{error}"
            return error

        def save_answer():
            nonlocal is_saved
            with SessionLocal() as session:
                assistant_msg = MessageCreate(
                    role="assistant",
                    content=full_answer,
                    sources=json.dumps(sources) if sources else None,
                    metrics=metrics,
                )
                saved_msg = conversation_service.add_message(session, conversation_id, assistant_msg)
                is_saved = True
                return {"message_id": saved_msg.id, "user_message_id": user_msg_id}

        try:
            try:
                rag_engine = RAGEngine()
                async for chunk in rag_engine.astream_answer_generator(request.query, chat_history=chat_history, answer_mode=request.answer_mode):
                    if chunk.get("error"):
                        error = append_error(str(chunk["error"]))
                        yield f"data: {json.dumps({'error': error})}\n\n"
                        break
                    if chunk.get("answer_reset"):
                        full_answer = ""
                        sources = []
                    if "answer" in chunk:
                        full_answer += chunk["answer"]
                    if "sources" in chunk:
                        sources = chunk["sources"]
                    if "metrics" in chunk:
                        metrics = chunk["metrics"]
                    yield f"data: {json.dumps(chunk)}\n\n"

                if not full_answer.strip():
                    error = append_error("本次请求未返回回答，请重新生成。")
                    yield f"data: {json.dumps({'error': error})}\n\n"
            except Exception as e:
                logger.error(f"Error in chat stream: {str(e)}", exc_info=True)
                error = append_error(str(e))
                yield f"data: {json.dumps({'error': error})}\n\n"

            yield f"data: {json.dumps({**save_answer(), 'done': True})}\n\n"
        finally:
            # If not saved (e.g. aborted or error) and we have some content, save it
            if not is_saved and full_answer:
                try:
                    logger.info("Saving partial message due to stream interruption")
                    save_answer()
                except Exception as save_error:
                    logger.error(f"Failed to save partial message: {str(save_error)}")

    return StreamingResponse(
            generate(), 
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"  # Disable buffering for Nginx/Proxies
            }
          )
