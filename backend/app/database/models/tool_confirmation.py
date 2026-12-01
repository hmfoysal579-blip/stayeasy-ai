"""Phase 7.4 — Tool confirmation model.

A pending-action record created when an AI-originated ACTION tool request
arrives. Human approves/rejects via authenticated endpoints.
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Index
from backend.app.database.base import Base


class ToolConfirmation(Base):
    """A pending human-approval request for an AI-originated ACTION tool.

    Table: tool_confirmations
    States: pending, executing, executed, failed, rejected, expired

    security invariants:
      - user_id and hotel_id are set from the authenticated session only.
      - arguments_json is a validated snapshot — immutable after creation.
      - Only user_id matching + hotel_id matching can access this record.
    """

    __tablename__ = "tool_confirmations"
    __table_args__ = (
        Index("ix_tool_confirmations_user_status", "user_id", "status"),
        Index("ix_tool_confirmations_status_expires", "status", "expires_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=True, index=True)
    tool_name = Column(String(64), nullable=False, index=True)
    arguments_json = Column(Text, nullable=False)
    summary_json = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="pending", index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    result_json = Column(Text, nullable=True)
