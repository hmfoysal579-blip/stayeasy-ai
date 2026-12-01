"""Phase 8.5 — Guest Request schemas."""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field

class GuestRequestCreate(BaseModel):
    room_id: int = Field(..., gt=0)
    department: str = Field(..., description="e.g., housekeeping, maintenance, room_service")
    message: str = Field(..., min_length=1, max_length=1000)

class GuestRequestReply(BaseModel):
    reply_message: str = Field(..., min_length=1, max_length=1000)
    status: str = Field("resolved", description="pending, in_progress, resolved")

class GuestRequestResponse(BaseModel):
    id: int
    hotel_id: int
    room_id: int
    department: str
    message: str
    reply_message: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
