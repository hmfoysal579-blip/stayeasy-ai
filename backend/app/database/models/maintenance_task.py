"""Maintenance task database model."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, Index,
)
from backend.app.database.base import Base


class MaintenanceTask(Base):
    """A maintenance task tied to one room and one hotel.

    Table: maintenance_tasks

    Lifecycle: pending -> in_progress -> completed (via PUT; no strict
    state machine in this increment).

    hotel_id, room_id are immutable after create. assigned_user_id can be
    reassigned; status, priority, and notes can be updated.
    """

    __tablename__ = "maintenance_tasks"
    __table_args__ = (
        Index("ix_maintenance_room_status", "room_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    assigned_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    priority = Column(String(10), nullable=False, default="normal")
    notes = Column(String(1000), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )