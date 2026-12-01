"""Notification database model (Phase 3 base + Phase 9.3 extensions)."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Index,
)
from backend.app.database.base import Base


class Notification(Base):
    """A notification targeted at one specific user OR a role, scoped to one hotel.

    Table: notifications

    Phase 9.3 additions:
      - role        : nullable; when set, notification targets all users with that role
      - priority    : normal by default, values: low, normal, high, urgent
      - link        : optional front-end route hint
      - read_at     : set when is_read transitions to True
    recipient_user_id is nullable (set when targeting a specific user).
    """
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_recipient_read", "recipient_user_id", "is_read"),
        Index("ix_notifications_hotel_recipient", "hotel_id", "recipient_user_id"),
        Index("ix_notifications_hotel_role", "hotel_id", "role"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    recipient_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    role = Column(String(50), nullable=True, index=True)
    category = Column(String(50), nullable=False, default="general")
    priority = Column(String(20), nullable=False, default="normal")
    title = Column(String(200), nullable=False)
    body = Column(String(2000), nullable=False)
    link = Column(String(255), nullable=True)
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    read_at = Column(DateTime, nullable=True)
