from fastapi import APIRouter
from app.api.endpoints import rag, documents, conversations, system, regenerations

api_router = APIRouter()
api_router.include_router(system.router, tags=["system"])
api_router.include_router(rag.router, prefix="/rag", tags=["rag"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(conversations.router, prefix="/conversations", tags=["conversations"])
api_router.include_router(regenerations.router, prefix="/conversations", tags=["conversations"])

