"""Phase 8.1 — Reception Pydantic schemas."""
from typing import Optional, List
from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, Field


class CheckinRequest(BaseModel):
    reservation_id: int = Field(gt=0)


class CheckoutRequest(BaseModel):
    reservation_id: int = Field(gt=0)


class RoomAssignRequest(BaseModel):
    reservation_id: int = Field(gt=0)
    room_id: int = Field(gt=0)


class ReceptionReservationView(BaseModel):
    """Enriched reservation view for reception staff.
    Excludes guest PII beyond first/last name for operational use.
    """
    id: int
    guest_id: int
    guest_first_name: str
    guest_last_name: str
    room_id: int
    room_number: str
    arrival_date: date
    departure_date: date
    status: str
    currency: Optional[str] = None
    total_price: Decimal
    nights: int
    checked_in_at: Optional[datetime] = None
    checked_out_at: Optional[datetime] = None


class ReceptionDashboardResponse(BaseModel):
    arrivals_today: int
    departures_today: int
    currently_checked_in: int
    pending_checkin: int
    rooms_available: int
    rooms_occupied: int
    rooms_need_attention: int
    as_of: datetime


class CheckinResponse(BaseModel):
    reservation_id: int
    status: str
    room_number: str
    checked_in_at: datetime
    message: str


class CheckoutResponse(BaseModel):
    reservation_id: int
    status: str
    room_number: str
    checked_out_at: datetime
    message: str


class RoomAssignResponse(BaseModel):
    reservation_id: int
    room_id: int
    room_number: str
    message: str


class ReceptionHistoryItem(BaseModel):
    id: int
    event_type: str
    actor_user_id: Optional[int] = None
    confirmation_id: Optional[int] = None
    outcome: Optional[str] = None
    created_at: datetime


class ReceptionHistoryResponse(BaseModel):
    items: List[ReceptionHistoryItem]
    count: int
