"""Anonymous demo sessions and a persistent, atomic daily request budget."""
from datetime import datetime, timezone
import hashlib
import hmac
import re
import secrets
import time

from fastapi import HTTPException, Request
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session
from starlette.datastructures import MutableHeaders
from starlette.responses import Response

from app.core.config import settings
from app.models.demo import DemoConversationOwner, DemoUsage

COOKIE_NAME = "rag_demo_visitor"
SESSION_SECONDS = 7 * 24 * 60 * 60


class DemoSessionMiddleware:
    def __init__(self, app):
        self.app = app
        self.secret = b""
        if settings.DEMO_MODE:
            settings.DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
            path = settings.DATA_DIRECTORY / ".session-secret"
            try:
                with path.open("x", encoding="ascii") as file:
                    file.write(secrets.token_hex(32))
                path.chmod(0o600)
            except FileExistsError:
                pass
            self.secret = path.read_bytes()

    def signature(self, value):
        return hmac.new(self.secret, value.encode(), hashlib.sha256).hexdigest()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not settings.DEMO_MODE:
            return await self.app(scope, receive, send)

        cookie = Request(scope).cookies.get(COOKIE_NAME, "")
        token = re.fullmatch(r"([0-9a-f]{32})\.([0-9]{1,12})\.([0-9a-f]{64})", cookie)
        valid = False
        if token:
            visitor, issued, signature = token.groups()
            valid = (
                0 <= time.time() - int(issued) < SESSION_SECONDS
                and hmac.compare_digest(signature, self.signature(f"{visitor}.{issued}"))
            )
        if not valid:
            visitor = secrets.token_hex(16)
            value = f"{visitor}.{int(time.time())}"
            cookie = f"{value}.{self.signature(value)}"
        scope.setdefault("state", {})["demo_visitor"] = visitor

        async def send_with_cookie(message):
            if message["type"] == "http.response.start" and not valid:
                response = Response()
                response.set_cookie(
                    COOKIE_NAME, cookie, max_age=SESSION_SECONDS, httponly=True,
                    secure=settings.DEMO_COOKIE_SECURE, samesite="lax", path="/",
                )
                MutableHeaders(scope=message).append("set-cookie", response.headers["set-cookie"])
            await send(message)

        await self.app(scope, receive, send_with_cookie)


def demo_visitor(request: Request = None):
    if not settings.DEMO_MODE:
        return None
    visitor = getattr(request.state, "demo_visitor", None) if request else None
    if not visitor:
        raise HTTPException(401, "请刷新页面以建立演示会话。")
    return visitor


def require_personal_mode():
    if settings.DEMO_MODE:
        raise HTTPException(403, "公开演示使用只读示例知识库；上传和删除仅在自用模式开放。")


def check_conversation_access(db: Session, conversation_id: str, request: Request = None):
    visitor = demo_visitor(request)
    if visitor and not db.query(DemoConversationOwner).filter_by(
        conversation_id=conversation_id, visitor_id=visitor
    ).first():
        raise HTTPException(404, "Conversation not found")


def consume_demo_budget(db: Session, request: Request, query: str):
    if not settings.DEMO_MODE:
        return
    visitor = demo_visitor(request)
    if not query.strip() or len(query) > 2000:
        raise HTTPException(422, "演示问题需为 1～2000 个字符。")
    day = datetime.now(timezone.utc).date().isoformat()
    for key, limit in [
        (f"{day}:visitor:{visitor}", settings.DEMO_VISITOR_DAILY_LIMIT),
        (f"{day}:global", settings.DEMO_DAILY_LIMIT),
    ]:
        stmt = insert(DemoUsage).values(key=key, count=1)
        stmt = stmt.on_conflict_do_update(
            index_elements=[DemoUsage.key], set_={"count": DemoUsage.count + 1},
            where=DemoUsage.count < limit,
        )
        if limit < 1 or db.execute(stmt).rowcount != 1:
            db.rollback()
            raise HTTPException(429, "今日演示额度已用完，请明天再来，或查看项目源码。")
    db.commit()
