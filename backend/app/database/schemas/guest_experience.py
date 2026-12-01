"""Phase 8.5 — Guest Experience Schemas."""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field

class ComplaintCreate(BaseModel):
    room_id: Optional[int] = None
    guest_id: Optional[int] = None
    category: str = "general"
    description: str = Field(..., min_length=1, max_length=1000)
    severity: str = Field("medium", description="low, medium, high")
    assigned_user_id: Optional[int] = None
    internal_notes: Optional[str] = None

class ComplaintUpdate(BaseModel):
    status: Optional[str] = None
    assigned_user_id: Optional[int] = None
    internal_notes: Optional[str] = None
    resolution_details: Optional[str] = None

class ComplaintResponse(BaseModel):
    id: int
    hotel_id: int
    room_id: Optional[int]
    guest_id: Optional[int]
    category: str
    description: str
    severity: str
    status: str
    assigned_user_id: Optional[int]
    internal_notes: Optional[str]
    resolution_details: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class FeedbackCreate(BaseModel):
    room_id: Optional[int] = None
    guest_id: Optional[int] = None
    rating: int = Field(..., ge=1, le=5)
    comments: Optional[str] = None

class FeedbackResponse(BaseModel):
    id: int
    hotel_id: int
    room_id: Optional[int]
    guest_id: Optional[int]
    rating: int
    comments: Optional[str]
    internal_followup: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class GuestExperienceStats(BaseModel):
    total_requests: int
    open_complaints: int
    high_priority_complaints: int
    average_rating: float
    total_feedback: int
