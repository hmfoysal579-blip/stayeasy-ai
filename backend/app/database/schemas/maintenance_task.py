"""Maintenance task Pydantic schemas"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


ALLOWED_MAINTENANCE_STATUSES = {"pending", "in_progress", "completed"}
ALLOWED_MAINTENANCE_PRIORITIES = {"low", "normal", "high", "urgent"}


def _validate_status(v):
    if v is None:
        return v
    if v not in ALLOWED_MAINTENANCE_STATUSES:
        raise ValueError(
            f"status must be one of: {sorted(ALLOWED_MAINTENANCE_STATUSES)}"
        )
    return v


def _validate_priority(v):
    if v is None:
        return v
    if v not in ALLOWED_MAINTENANCE_PRIORITIES:
        raise ValueError(
            f"priority must be one of: {sorted(ALLOWED_MAINTENANCE_PRIORITIES)}"
        )
    return v


class MaintenanceTaskBase(BaseModel):
    """Base Maintenance Task schema"""
    hotel_id: int = Field(..., gt=0)
    room_id: int = Field(..., gt=0)
    assigned_user_id: Optional[int] = Field(None, gt=0)
    status: Optional[str] = "pending"
    priority: Optional[str] = "normal"
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        return _validate_status(v)

    @field_validator("priority")
    @classmethod
    def _priority(cls, v):
        return _validate_priority(v)


class MaintenanceTaskCreate(MaintenanceTaskBase):
    """Create schema"""
    pass


class MaintenanceTaskUpdate(BaseModel):
    """Update schema. hotel_id, room_id are immutable."""
    assigned_user_id: Optional[int] = Field(None, gt=0)
    status: Optional[str] = None
    priority: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        return _validate_status(v)

    @field_validator("priority")
    @classmethod
    def _priority(cls, v):
        return _validate_priority(v)


class MaintenanceTaskResponse(BaseModel):
    """Response schema. Includes room_number for client convenience."""
    id: int
    hotel_id: int
    room_id: int
    room_number: Optional[str] = None
    assigned_user_id: Optional[int] = None
    status: str
    priority: str
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True