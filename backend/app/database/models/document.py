"""Document model (Phase 6.1)."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, Index,
)
from backend.app.database.base import Base


class Document(Base):
    """A hotel-scoped document record.

    Table: documents

    Status is server-controlled and always 'uploaded' in Phase 6.1 (D13).
    No is_active — no soft-delete, no DELETE endpoints (D6).
    """

    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_hotel_status", "hotel_id", "status"),
        Index("ix_documents_hotel_created", "hotel_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    uploaded_by_user_id = Column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(64), nullable=False, unique=True, index=True)
    content_type = Column(String(100), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="uploaded")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
