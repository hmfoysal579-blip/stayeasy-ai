"""Conversation database model (Step 5.1)."""
from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Index
from backend.app.database.base import Base


class Conversation(Base):
    """A conversation owned by one user. Messages belong to a conversation.

    Table: conversations

    Ownership (strict): a conversation is accessible only when BOTH
      - Conversation.user_id == current_user.id
      - Conversation.hotel_id == current_user.hotel_id (NULL matches NULL)

    Any scope change revokes access to prior conversations:
      - Hotel reassignment (Hotel A -> Hotel B)
      - Global -> hotel-associated transition
      - Hotel-associated -> global transition

    Cross-scope access returns 404, consistent with the project policy
    of not revealing whether a resource exists.
    """

    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_user_updated", "user_id", "updated_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
