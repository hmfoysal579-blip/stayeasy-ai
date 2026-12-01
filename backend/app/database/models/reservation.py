"""Reservation database model."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, Date, Numeric, ForeignKey, Index,
)
from backend.app.database.base import Base


class Reservation(Base):
    """Reservation links a Hotel, Guest, and Room with dates and pricing.

    Table: reservations

    Pricing:
        total_price is the FULL agreed price for the whole stay, not a
        nightly rate. Nightly = total_price / (departure - arrival).days.

    Status policy (see schemas/reservation.py for ALLOWED_TRANSITIONS):
        pending    -> initial state on create
        confirmed  -> confirmed booking
        cancelled  -> terminal (only via DELETE)
        completed  -> terminal (stay finished)

    Hotel-level isolation enforced in the API layer, not the model.
    """

    __tablename__ = "reservations"
    __table_args__ = (
        Index("ix_reservations_room_status", "room_id", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    arrival_date = Column(Date, nullable=False, index=True)
    departure_date = Column(Date, nullable=False, index=True)
    total_price = Column(Numeric(10, 2), nullable=False, default=0)
    currency = Column(String(10), nullable=False, default="USD")
    status = Column(String(20), nullable=False, default="pending", index=True)
    # Phase 8.1: check-in / check-out tracking (nullable, backward-compatible)
    checked_in_at = Column(DateTime, nullable=True, index=True)
    checked_out_at = Column(DateTime, nullable=True, index=True)
    checked_in_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )