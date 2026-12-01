"""Reservation Pydantic schemas"""
from typing import Optional
from datetime import datetime, date
from decimal import Decimal
from pydantic import (
    BaseModel, Field, field_validator, model_validator, computed_field,
)


# ---------------------------------------------------------------------------
# Status policy (single source of truth for the whole module)
# ---------------------------------------------------------------------------

ALLOWED_RESERVATION_STATUSES = {"pending", "confirmed", "cancelled", "completed"}
TERMINAL_STATUSES = {"cancelled", "completed"}
ACTIVE_STATUSES = ("pending", "confirmed")   # tuple: for SQLAlchemy .in_()

# PUT-permitted transitions. Cancellation is only via DELETE.
ALLOWED_TRANSITIONS = {
    "pending": {"confirmed"},
    "confirmed": {"completed"},
    "cancelled": set(),
    "completed": set(),
}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ReservationBase(BaseModel):
    """Base Reservation schema"""
    hotel_id: int = Field(..., gt=0)
    guest_id: int = Field(..., gt=0)
    room_id: int = Field(..., gt=0)
    arrival_date: date
    departure_date: date
    total_price: Decimal = Field(..., ge=0)
    currency: Optional[str] = Field("USD", max_length=10)

    @model_validator(mode="after")
    def _validate_date_range(self):
        if self.arrival_date >= self.departure_date:
            raise ValueError(
                "departure_date must be strictly after arrival_date"
            )
        return self


class ReservationCreate(ReservationBase):
    """Reservation creation schema. Status always starts as 'pending'."""
    pass


class ReservationUpdate(BaseModel):
    """Reservation update schema.

    hotel_id, guest_id, room_id are intentionally NOT updatable.
    To change them, cancel and rebook.
    """
    arrival_date: Optional[date] = None
    departure_date: Optional[date] = None
    total_price: Optional[Decimal] = Field(None, ge=0)
    status: Optional[str] = None

    @field_validator("status")
    @classmethod
    def _valid_status(cls, v):
        if v is None:
            return v
        if v not in ALLOWED_RESERVATION_STATUSES:
            raise ValueError(
                f"status must be one of: {sorted(ALLOWED_RESERVATION_STATUSES)}"
            )
        return v

    @model_validator(mode="after")
    def _validate_date_range_if_both(self):
        if self.arrival_date is not None and self.departure_date is not None:
            if self.arrival_date >= self.departure_date:
                raise ValueError(
                    "departure_date must be strictly after arrival_date"
                )
        return self


class ReservationResponse(BaseModel):
    """Reservation response schema."""
    id: int
    hotel_id: int
    guest_id: int
    room_id: int
    arrival_date: date
    departure_date: date
    total_price: Decimal
    currency: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def nights(self) -> int:
        return (self.departure_date - self.arrival_date).days

    class Config:
        from_attributes = True