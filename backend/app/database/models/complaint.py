"""Complaint database model."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, Index,
)
from backend.app.database.base import Base


class Complaint(Base):
    """A guest complaint tied to one hotel; optionally to a room.

    Table: complaints

    Lifecycle: open -> in_progress -> resolved (via PUT; no strict
    state machine in this increment).

    hotel_id, guest_id, room_id are immutable after create. status,
    priority, subject, description, resolution_notes can be updated.
    """

    __tablename__ = "complaints"
    __table_args__ = (
        Index("ix_hotel_complaints_status", "hotel_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True, index=True)
    subject = Column(String(255), nullable=False)
    description = Column(String(2000), nullable=False)
    status = Column(String(20), nullable=False, default="open", index=True)
    priority = Column(String(10), nullable=False, default="normal")
    resolution_notes = Column(String(2000), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )