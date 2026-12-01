"""Complaint Pydantic schemas"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


ALLOWED_COMPLAINT_STATUSES = {"open", "in_progress", "resolved"}
ALLOWED_COMPLAINT_PRIORITIES = {"low", "normal", "high", "urgent"}


def _validate_status(v):
    if v is None:
        return v
    if v not in ALLOWED_COMPLAINT_STATUSES:
        raise ValueError(f"status must be one of: {sorted(ALLOWED_COMPLAINT_STATUSES)}")
    return v


def _validate_priority(v):
    if v is None:
        return v
    if v not in ALLOWED_COMPLAINT_PRIORITIES:
        raise ValueError(f"priority must be one of: {sorted(ALLOWED_COMPLAINT_PRIORITIES)}")
    return v


class ComplaintBase(BaseModel):
    """Base Complaint schema"""
    hotel_id: int = Field(..., gt=0)
    guest_id: int = Field(..., gt=0)
    room_id: Optional[int] = Field(None, gt=0)
    subject: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1, max_length=2000)
    status: Optional[str] = "open"
    priority: Optional[str] = "normal"

    @field_validator("subject", "description")
    @classmethod
    def _not_blank(cls, v):
        if v is None or not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        return _validate_status(v)

    @field_validator("priority")
    @classmethod
    def _priority(cls, v):
        return _validate_priority(v)


class ComplaintCreate(ComplaintBase):
    """Create schema"""
    pass


class ComplaintUpdate(BaseModel):
    """Update schema. hotel_id, guest_id, room_id are immutable."""
    subject: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, min_length=1, max_length=2000)
    status: Optional[str] = None
    priority: Optional[str] = None
    resolution_notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("subject", "description")
    @classmethod
    def _not_blank(cls, v):
        if v is None:
            return v
        if not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        return _validate_status(v)

    @field_validator("priority")
    @classmethod
    def _priority(cls, v):
        return _validate_priority(v)


class ComplaintResponse(BaseModel):
    """Response schema"""
    id: int
    hotel_id: int
    guest_id: int
    room_id: Optional[int] = None
    subject: str
    description: str
    status: str
    priority: str
    resolution_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True