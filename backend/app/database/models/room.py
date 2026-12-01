"""Room database model"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Numeric, UniqueConstraint,
)
from backend.app.database.base import Base


class Room(Base):
    """Room database model.

    A room belongs to exactly one hotel. room_number is unique within each hotel.
    """

    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("hotel_id", "room_number", name="uq_room_hotel_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    room_number = Column(String, nullable=False, index=True)
    room_type = Column(String, nullable=False)
    capacity = Column(Integer, nullable=False)
    floor = Column(Integer, nullable=True)
    base_price = Column(Numeric(10, 2), nullable=False, default=0)
    description = Column(String, nullable=True)
    currency = Column(String, nullable=False, default="USD")
    status = Column(String, nullable=False, default="available")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
