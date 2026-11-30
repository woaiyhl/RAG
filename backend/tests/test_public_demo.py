from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.api import api_router
from app.api.endpoints import conversations, regenerations
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.demo import COOKIE_NAME, DemoSessionMiddleware
from app.models.document import DocumentModel


@pytest.fixture
def demo_app(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    monkeypatch.setattr(settings, "DATA_DIRECTORY", tmp_path)
    monkeypatch.setattr(settings, "DEMO_COOKIE_SECURE", False)
    monkeypatch.setattr(settings, "DEMO_DAILY_LIMIT", 100)
    monkeypatch.setattr(settings, "DEMO_VISITOR_DAILY_LIMIT", 10)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)

    def database():
        with factory() as db:
            yield db

    async def stream(*args, **kwargs):
        yield {"answer": "示例回答"}
        yield {"sources": []}

    monkeypatch.setattr(conversations, "SessionLocal", factory)
    monkeypatch.setattr(conversations, "RAGEngine", lambda: SimpleNamespace(astream_answer_generator=stream))
    monkeypatch.setattr(regenerations, "SessionLocal", factory)
    monkeypatch.setattr(regenerations, "RAGEngine", lambda: SimpleNamespace(astream_answer_generator=stream))
    app = FastAPI()
    app.include_router(api_router, prefix="/api/v1")
    app.add_middleware(DemoSessionMiddleware)
    app.dependency_overrides[get_db] = database
    yield app, factory
    engine.dispose()


def new_conversation(client):
    response = client.post("/api/v1/conversations/", json={})
    assert response.status_code == 200
    return response.json()["id"]


def test_demo_sessions_isolate_every_conversation_route(demo_app):
    app, _ = demo_app
    with TestClient(app) as alice, TestClient(app) as bob:
        conversation_id = new_conversation(alice)
        assert len(alice.get("/api/v1/conversations/").json()) == 1
        assert bob.get("/api/v1/conversations/").json() == []
        assert alice.cookies[COOKIE_NAME] != bob.cookies[COOKIE_NAME]
        root = f"/api/v1/conversations/{conversation_id}"
        for method, path, body in [
            ("GET", root, None), ("DELETE", root, None),
            ("DELETE", root + "/messages/1", None),
            ("POST", root + "/chat", {"query": "获取其他人的对话"}),
        ]:
            assert bob.request(method, path, json=body).status_code == 404
        assert alice.post(root + "/chat", json={"query": "发布流程？"}).status_code == 200
        history = alice.get(root).json()["messages"]
        assert [message["content"] for message in history] == ["发布流程？", "示例回答"]
        assert alice.delete(root + f"/messages/{history[-1]['id']}").status_code == 200
        assert alice.delete(root).status_code == 200


def test_forged_cookie_cannot_access_original_session(demo_app):
    app, _ = demo_app
    with TestClient(app) as client:
        conversation_id = new_conversation(client)
        value = client.cookies[COOKIE_NAME]
        client.cookies.clear()
        client.cookies.set(COOKIE_NAME, value[:-1] + ("0" if value[-1] != "0" else "1"))
        assert client.get(f"/api/v1/conversations/{conversation_id}").status_code == 404


def test_regeneration_respects_owner_and_budget_without_deleting_original(demo_app, monkeypatch):
    from app.models.conversation import MessageRegeneration
    app, factory = demo_app
    monkeypatch.setattr(settings, "DEMO_VISITOR_DAILY_LIMIT", 2)
    with TestClient(app) as alice, TestClient(app) as bob:
        root = f"/api/v1/conversations/{new_conversation(alice)}"
        assert alice.post(root + "/chat", json={"query": "发布流程？"}).status_code == 200
        before = alice.get(root).json()["messages"]
        path = root + f"/messages/{before[-1]['id']}/regenerate"
        assert bob.post(path, json={}).status_code == 404
        assert alice.post(path, json={}).status_code == 200
        saved = alice.get(root).json()["messages"]
        assert [message["id"] for message in saved] == [message["id"] for message in before]
        assert saved[-1]["regeneration"]["status"] == "succeeded"
        assert alice.post(path, json={}).status_code == 429
        after = alice.get(root).json()["messages"]
        assert after == saved
        with factory() as db:
            assert db.query(MessageRegeneration).count() == 1
            assert db.query(MessageRegeneration).filter_by(status="generating").count() == 0


@pytest.mark.parametrize("cookie", ["invalid", "a" * 32 + "." + "9" * 5000 + "." + "b" * 64])
def test_malformed_session_is_replaced_without_server_error(demo_app, cookie):
    app, _ = demo_app
    with TestClient(app) as client:
        client.cookies.set(COOKIE_NAME, cookie)
        response = client.get("/api/v1/config")
        assert response.status_code == 200
        assert "HttpOnly" in response.headers["set-cookie"]


def test_read_only_and_legacy_chat_routes_are_enforced_on_server(demo_app):
    app, _ = demo_app
    with TestClient(app) as client:
        assert client.post("/api/v1/rag/upload", files={"file": ("x.md", b"test")}).status_code == 403
        assert client.delete("/api/v1/documents/1").status_code == 403
        for path in ["/api/v1/rag/chat", "/api/v1/rag/chat/stream"]:
            assert client.post(path, json={"query": "test"}).status_code == 403


def test_visitor_and_global_quotas_are_persisted_and_atomic(demo_app, monkeypatch):
    app, _ = demo_app
    monkeypatch.setattr(settings, "DEMO_VISITOR_DAILY_LIMIT", 1)
    monkeypatch.setattr(settings, "DEMO_DAILY_LIMIT", 2)
    with TestClient(app) as alice, TestClient(app) as bob, TestClient(app) as charlie:
        root = f"/api/v1/conversations/{new_conversation(alice)}/chat"
        assert alice.post(root, json={"query": "首次"}).status_code == 200
        assert alice.post(root, json={"query": "超限"}).status_code == 429
        root = f"/api/v1/conversations/{new_conversation(bob)}/chat"
        assert bob.post(root, json={"query": "独立额度"}).status_code == 200
        root = f"/api/v1/conversations/{new_conversation(charlie)}/chat"
        assert charlie.post(root, json={"query": "全站超限"}).status_code == 429
        # A different request/session is still subject to the saved global budget.
        assert charlie.post(root, json={"query": "重试"}).status_code == 429


@pytest.mark.parametrize("query", [" ", "问" * 2001])
def test_invalid_query_does_not_create_messages(demo_app, query):
    app, _ = demo_app
    with TestClient(app) as client:
        root = f"/api/v1/conversations/{new_conversation(client)}"
        assert client.post(root + "/chat", json={"query": query}).status_code == 422
        assert client.get(root).json()["messages"] == []


def test_health_and_config_distinguish_unprepared_and_seeded_knowledge(demo_app):
    app, factory = demo_app
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
        assert client.get("/api/v1/config").json()["sample_questions"] == []
        with factory() as db:
            db.add(DocumentModel(filename="sample.md", status="processed"))
            db.commit()
        config = client.get("/api/v1/config").json()
        assert config["demo_mode"] is True
        assert config["document_count"] == 1
        assert len(config["sample_questions"]) == 3
        assert client.get("/api/v1/health").status_code == 200


def test_personal_mode_retains_existing_conversation_access(demo_app, monkeypatch):
    app, _ = demo_app
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    with TestClient(app) as alice, TestClient(app) as bob:
        conversation_id = new_conversation(alice)
        assert COOKIE_NAME not in alice.cookies
        assert bob.get(f"/api/v1/conversations/{conversation_id}").status_code == 200


def test_seed_is_idempotent_and_rejects_embedding_profile_changes(demo_app, monkeypatch):
    from app import seed_demo
    app, factory = demo_app
    inserted = []
    fake_store = SimpleNamespace(
        vector_db=SimpleNamespace(_collection=SimpleNamespace(delete=lambda **kwargs: None)),
        add_documents=lambda chunks: inserted.extend(chunks),
    )
    monkeypatch.setattr(settings, "USE_MOCK_RAG", True)
    monkeypatch.setattr(seed_demo, "engine", factory.kw["bind"])
    monkeypatch.setattr(seed_demo, "SessionLocal", factory)
    monkeypatch.setattr(seed_demo, "VectorStoreService", lambda: fake_store)
    seed_demo.seed_demo()
    first_count = len(inserted)
    assert first_count > 0
    seed_demo.seed_demo()
    assert len(inserted) == first_count
    with factory() as db:
        assert db.query(DocumentModel).filter_by(status="processed").count() == 3
    monkeypatch.setattr(settings, "EMBEDDING_MODEL_NAME", "changed-model")
    with pytest.raises(RuntimeError, match="嵌入配置已变化"):
        seed_demo.seed_demo()
