"""Message database model (Step 5.1)."""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index
from backend.app.database.base import Base


class Message(Base):
    """A single message within a conversation.

    Table: messages

    role is 'user' or 'assistant' (validated by the Chat API before insert).
    content max 8000 chars, matching ChatMessageRequest's limit.
    ON DELETE CASCADE is declared, but SQLite does not enforce foreign keys
    by default (PRAGMA foreign_keys). The cascade intent is preserved for a
    future step that enables enforcement.
    """

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conv_created", "conversation_id", "created_at"),
        Index("ix_messages_conv_id", "conversation_id", "id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)
    content = Column(String(8000), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
