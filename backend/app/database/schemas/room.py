"""Room Pydantic schemas"""
from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field, field_validator


ALLOWED_ROOM_STATUSES = {
    "available", "occupied", "reserved", "maintenance", "out_of_service",
}


class RoomBase(BaseModel):
    """Base Room schema"""
    hotel_id: int = Field(..., gt=0)
    room_number: str = Field(..., min_length=1, max_length=50)
    room_type: str = Field(..., min_length=1, max_length=100)
    capacity: int = Field(..., gt=0)
    floor: Optional[int] = None
    base_price: Decimal = Field(..., ge=0)
    description: Optional[str] = Field(None, max_length=1000)
    currency: Optional[str] = Field("USD", max_length=10)
    status: Optional[str] = Field("available")

    @field_validator("room_number", "room_type")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if v is None or not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("status")
    @classmethod
    def _valid_status(cls, v):
        if v is None:
            return "available"
        if v not in ALLOWED_ROOM_STATUSES:
            raise ValueError(f"status must be one of: {sorted(ALLOWED_ROOM_STATUSES)}")
        return v


class RoomCreate(RoomBase):
    """Room creation schema"""
    pass


class RoomUpdate(BaseModel):
    """Room update schema. hotel_id is not updatable."""
    room_number: Optional[str] = Field(None, min_length=1, max_length=50)
    room_type: Optional[str] = Field(None, min_length=1, max_length=100)
    capacity: Optional[int] = Field(None, gt=0)
    floor: Optional[int] = None
    base_price: Optional[Decimal] = Field(None, ge=0)
    description: Optional[str] = Field(None, max_length=1000)
    currency: Optional[str] = Field(None, max_length=10)
    status: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("room_number", "room_type")
    @classmethod
    def _not_blank(cls, v):
        if v is None:
            return v
        if not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("status")
    @classmethod
    def _valid_status(cls, v):
        if v is None:
            return v
        if v not in ALLOWED_ROOM_STATUSES:
            raise ValueError(f"status must be one of: {sorted(ALLOWED_ROOM_STATUSES)}")
        return v


class RoomResponse(BaseModel):
    """Room response schema. Never includes password/token/secret fields."""
    id: int
    hotel_id: int
    room_number: str
    room_type: str
    capacity: int
    floor: Optional[int] = None
    base_price: Decimal
    description: Optional[str] = None
    currency: Optional[str] = None
    status: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
