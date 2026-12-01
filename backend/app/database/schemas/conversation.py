"""Conversation Pydantic schemas (Step 5.1)."""
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    """A single message in a conversation."""
    id: int
    role: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    """Conversation summary for the list endpoint."""
    id: int
    created_at: datetime
    updated_at: datetime
    message_count: int


class ConversationDetailResponse(BaseModel):
    """Conversation with all its messages in chronological order."""
    id: int
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse] = Field(default_factory=list)
