"""Phase 9.1 — Manager Dashboard Schemas."""
from typing import List, Dict, Any
from pydantic import BaseModel

class ManagementDashboardResponse(BaseModel):
    occupancy_rate: float
    guest_satisfaction: float
    available_rooms: int
    occupied_rooms: int
    maintenance_rooms: int
    todays_arrivals: int
    todays_departures: int
    upcoming_arrivals_7_days: int
    pending_housekeeping: int
    active_maintenance: int
    active_restaurant_orders: int
    open_complaints: int
    room_status_breakdown: List[Dict[str, Any]]
    reservation_status_distribution: Dict[str, int]
    alerts: List[Dict[str, Any]]
