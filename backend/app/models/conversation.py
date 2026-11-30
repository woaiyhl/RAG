from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base
from datetime import datetime
import uuid
import json

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String, default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(String, ForeignKey("conversations.id"), index=True)
    role = Column(String) # user, assistant
    content = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    sources = Column(Text, nullable=True) # JSON string of sources

    conversation = relationship("Conversation", back_populates="messages")
    trace = relationship("MessageTrace", uselist=False, cascade="all, delete-orphan")
    regenerations = relationship("MessageRegeneration", cascade="all, delete-orphan",
                                 order_by="MessageRegeneration.created_at.desc()", lazy="selectin")

    @property
    def metrics(self):
        return json.loads(self.trace.data) if self.trace else None

    @property
    def regeneration(self):
        return self.regenerations[0] if self.regenerations else None


class MessageTrace(Base):
    __tablename__ = "message_traces"

    message_id = Column(Integer, ForeignKey("messages.id"), primary_key=True)
    data = Column(Text, nullable=False)


class MessageRegeneration(Base):
    __tablename__ = "message_regenerations"
    __table_args__ = (UniqueConstraint("message_id", "active_slot", name="uq_active_message_regeneration"),)

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = Column(Integer, ForeignKey("messages.id"), nullable=False, index=True)
    status = Column(String, nullable=False, default="generating")
    # Ended attempts use NULL, so only a running attempt occupies the unique slot.
    active_slot = Column(Integer, nullable=True, default=1)
    answer_mode = Column(String, nullable=False)
    error = Column(Text, nullable=True)
    metrics_data = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
