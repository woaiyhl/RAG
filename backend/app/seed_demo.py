"""Explicit, repeatable sample import. Never runs against the personal database."""
import shutil
import json

from app.core.config import BACKEND_DIRECTORY, settings
from app.core.database import Base, SessionLocal, engine
from app.models import conversation, demo, document
from app.models.document import DocumentModel
from app.services.document_service import DocumentService
from app.services.vector_store import VectorStoreService


def seed_demo():
    if not settings.DEMO_MODE:
        raise RuntimeError("示例导入仅允许在 DEMO_MODE=true 下执行。")
    if not settings.USE_MOCK_RAG and not settings.is_api_key_valid():
        raise RuntimeError("请先配置模型服务；无 API 的界面演示请显式设置 USE_MOCK_RAG=true。")
    Base.metadata.create_all(engine)
    upload_dir = settings.DATA_DIRECTORY / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    profile = {"mock": settings.USE_MOCK_RAG, "model": settings.EMBEDDING_MODEL_NAME,
               "base": settings.OPENAI_API_BASE}
    profile_path = settings.DATA_DIRECTORY / ".embedding-profile.json"
    if profile_path.exists() and json.loads(profile_path.read_text()) != profile:
        raise RuntimeError("嵌入配置已变化，请指定新的 DATA_DIRECTORY 后重新初始化，避免混用索引。")
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    vector_store = VectorStoreService()
    with SessionLocal() as db:
        for path in sorted((BACKEND_DIRECTORY / "demo").glob("*.md")):
            record = db.query(DocumentModel).filter_by(filename=path.name).first()
            destination = upload_dir / f"{record.id}_{path.name}" if record else None
            if record and record.status == "processed" and destination.exists() and destination.read_bytes() == path.read_bytes():
                print(f"Already imported: {path.name}")
                continue
            if record is None:
                record = DocumentModel(filename=path.name, status="processing", file_size=path.stat().st_size)
                db.add(record)
                db.commit()
                db.refresh(record)
            destination = upload_dir / f"{record.id}_{path.name}"
            record.status = "processing"
            db.commit()
            shutil.copyfile(path, destination)
            # Remove an incomplete previous attempt before retrying.
            vector_store.vector_db._collection.delete(where={"file_id": str(record.id)})
            try:
                chunks = DocumentService().load_and_split(str(destination))
                for chunk in chunks:
                    chunk.metadata.update(file_id=str(record.id), filename=path.name)
                vector_store.add_documents(chunks)
                record.status = "processed"
                record.file_size = path.stat().st_size
                db.commit()
                print(f"Imported {path.name}: {len(chunks)} chunks")
            except Exception:
                record.status = "error"
                db.commit()
                raise


if __name__ == "__main__":
    seed_demo()
