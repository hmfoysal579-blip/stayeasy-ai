"""Phase 8.5 — Guest Experience models (Complaints & Feedback)."""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Numeric
from backend.app.database.base import Base

class GuestComplaint(Base):
    __tablename__ = "guest_complaints"

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True, index=True)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=True, index=True)
    
    category = Column(String(50), nullable=False, default="general")
    description = Column(Text, nullable=False)
    severity = Column(String(20), nullable=False, default="medium") # low, medium, high
    status = Column(String(20), nullable=False, default="new") # new, investigating, resolved, closed
    
    assigned_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    internal_notes = Column(Text, nullable=True)
    resolution_details = Column(Text, nullable=True)
    
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

class GuestFeedback(Base):
    __tablename__ = "guest_feedback"
    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True, index=True)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=True, index=True)
    
    rating = Column(Integer, nullable=False) # 1 to 5
    comments = Column(Text, nullable=True)
    internal_followup = Column(Text, nullable=True)
    
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
