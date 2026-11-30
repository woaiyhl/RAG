from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class MessageBase(BaseModel):
    role: str
    content: str
    sources: Optional[str] = None
    metrics: Optional[dict] = None

class MessageCreate(MessageBase):
    pass

class RegenerationInfo(BaseModel):
    id: str
    status: str
    answer_mode: str
    error: Optional[str] = None
    created_at: datetime
    finished_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class Message(MessageBase):
    id: int
    conversation_id: str
    created_at: datetime
    regeneration: Optional[RegenerationInfo] = None

    class Config:
        from_attributes = True

class ConversationBase(BaseModel):
    title: Optional[str] = "New Chat"

class ConversationCreate(ConversationBase):
    pass

class Conversation(ConversationBase):
    id: str
    created_at: datetime
    updated_at: datetime
    # messages: List[Message] = [] # By default we might not want to load all messages for list view

    class Config:
        from_attributes = True

class ConversationDetail(Conversation):
    messages: List[Message] = []
