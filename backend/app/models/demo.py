"""Separate tables keep existing personal databases compatible without column migrations."""
from sqlalchemy import Column, ForeignKey, Integer, String
from app.core.database import Base


class DemoConversationOwner(Base):
    __tablename__ = "demo_conversation_owners"

    conversation_id = Column(String, ForeignKey("conversations.id"), primary_key=True)
    visitor_id = Column(String, nullable=False, index=True)


class DemoUsage(Base):
    __tablename__ = "demo_usage"

    key = Column(String, primary_key=True)
    count = Column(Integer, nullable=False, default=0)
