from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.document import DocumentModel

router = APIRouter()

SAMPLE_QUESTIONS = [
    "Atlas 服务发布前需要检查哪些项目？",
    "Atlas 发布后出现 502，应该按什么顺序排查？",
    "Atlas 的数据库备份与回滚分别怎么做？",
]


@router.get("/config")
def public_config(db: Session = Depends(get_db)):
    ready = db.query(DocumentModel).filter_by(status="processed").count()
    return {
        "demo_mode": settings.DEMO_MODE,
        "mock_mode": settings.USE_MOCK_RAG,
        "knowledge_ready": ready > 0,
        "document_count": ready,
        "sample_questions": SAMPLE_QUESTIONS if settings.DEMO_MODE and ready else [],
        "visitor_daily_limit": settings.DEMO_VISITOR_DAILY_LIMIT if settings.DEMO_MODE else None,
    }


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        ready = db.query(DocumentModel).filter_by(status="processed").count()
        if settings.DEMO_MODE and not ready:
            raise HTTPException(503, "示例知识库尚未初始化，请执行 python -m app.seed_demo。")
        return {"status": "ok", "database": "ok", "knowledge_ready": ready > 0}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Database unavailable")
