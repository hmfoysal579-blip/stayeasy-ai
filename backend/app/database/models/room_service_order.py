"""Room Service Order database model."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, Numeric, Index,
)
from backend.app.database.base import Base


class RoomServiceOrder(Base):
    """A room service order for a hotel guest.

    Table: room_service_orders

    Statuses: pending -> preparing -> delivered (terminal)
              pending -> cancelled (terminal)
              preparing -> cancelled (terminal)

    Items live in room_service_order_items with price snapshots.
    total_amount is computed server-side at create and is immutable.
    Reception creates orders; restaurant fulfills them.
    """

    __tablename__ = "room_service_orders"
    __table_args__ = (
        Index("ix_room_service_orders_hotel_status", "hotel_id", "status"),
        Index("ix_room_service_orders_hotel_guest", "hotel_id", "guest_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    total_amount = Column(Numeric(10, 2), nullable=False, default=0)
    currency = Column(String(10), nullable=False, default="USD")
    notes = Column(String(1000), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )