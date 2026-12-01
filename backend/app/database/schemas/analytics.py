"""Phase 9.2 — Analytics Trends Schemas."""
from typing import List, Dict, Any
from datetime import date
from pydantic import BaseModel

class DailyOccupancy(BaseModel):
    date: str
    occupied: int
    total_rooms: int
    occupancy_rate: float

class DailyReservations(BaseModel):
    date: str
    created: int
    checked_in: int
    checked_out: int
    cancelled: int

class DailyDepartment(BaseModel):
    date: str
    created: int
    completed: int

class DailyGuestExp(BaseModel):
    date: str
    requests: int
    complaints: int
    feedback: int
    avg_rating: float

class AnalyticsTrendsResponse(BaseModel):
    period_start: str
    period_end: str
    days: int
    total_rooms: int
    occupancy: List[DailyOccupancy]
    reservations: List[DailyReservations]
    housekeeping: List[DailyDepartment]
    maintenance: List[DailyDepartment]
    restaurant: List[DailyDepartment]
    guest_experience: List[DailyGuestExp]
