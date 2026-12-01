"""Long-term memory item model (Step 5.3)."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey,
    CheckConstraint, Index,
)
from backend.app.database.base import Base


class MemoryItem(Base):
    """One long-term memory record, either user-scoped or hotel-scoped.

    Table: memory_items

    Invariants (enforced at API layer; CHECK constraint present for
    portability, though SQLite may not enforce it):
      - scope='user':  user_id NOT NULL, hotel_id NULL
      - scope='hotel': hotel_id NOT NULL, user_id NULL

    is_active: prepared for Step 5.4 soft-delete. Step 5.3 does not
    toggle it.
    """

    __tablename__ = "memory_items"
    __table_args__ = (
        CheckConstraint(
            "(scope = 'user' AND user_id IS NOT NULL AND hotel_id IS NULL) OR "
            "(scope = 'hotel' AND user_id IS NULL AND hotel_id IS NOT NULL)",
            name="ck_memory_items_scope_ownership",
        ),
        Index("ix_memory_items_scope_user_active", "scope", "user_id", "is_active"),
        Index("ix_memory_items_scope_hotel_active", "scope", "hotel_id", "is_active"),
    )

    id = Column(Integer, primary_key=True, index=True)
    scope = Column(String(10), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=True, index=True)
    category = Column(String(20), nullable=False)
    content = Column(String(2000), nullable=False)
    source_conversation_id = Column(
        Integer, ForeignKey("conversations.id"), nullable=True, index=True
    )
    created_by_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
