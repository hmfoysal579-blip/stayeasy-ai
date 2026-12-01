"""Phase 8.5 — Guest Request (Ticketing) model."""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Index
from backend.app.database.base import Base

class GuestRequest(Base):
    """A guest request routed to a specific department."""
    __tablename__ = "guest_requests"
    __table_args__ = (
        Index("ix_guest_requests_hotel_dept", "hotel_id", "department"),
        Index("ix_guest_requests_status", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False, index=True)
    
    # Which department gets this? 'housekeeping', 'maintenance', 'room_service', etc.
    department = Column(String(32), nullable=False, index=True)
    
    message = Column(Text, nullable=False)
    reply_message = Column(Text, nullable=True)
    
    # 'pending', 'in_progress', 'resolved'
    status = Column(String(20), nullable=False, default="pending")
    
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
