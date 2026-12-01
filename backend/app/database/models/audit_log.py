"""Phase 7.5 — AuditLog model (append-only)."""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Index
from backend.app.database.base import Base


class AuditLog(Base):
    """Append-only audit record.

    No update or delete paths are exposed by application code.
    Actor and hotel are always derived server-side from the authenticated user.
    """
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_hotel_created", "hotel_id", "created_at"),
        Index("ix_audit_logs_event_created", "event_type", "created_at"),
        Index("ix_audit_logs_actor_created", "actor_user_id", "created_at"),
        Index("ix_audit_logs_confirmation", "confirmation_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    tool_name = Column(String(64), nullable=True)
    resource_type = Column(String(64), nullable=True)
    resource_ref = Column(String(255), nullable=True)
    confirmation_id = Column(Integer, nullable=True)
    outcome = Column(String(32), nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
