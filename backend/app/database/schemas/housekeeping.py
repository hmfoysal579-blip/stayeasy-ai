"""Phase 8.2 — Housekeeping dashboard + history schemas.

NOTE: the existing schemas/housekeeping_task.py provides Create / Update /
Response models for individual tasks. This file only adds the aggregate
dashboard response and the history response for Phase 8.2.
"""
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel


class HousekeepingDashboardResponse(BaseModel):
    total_rooms: int
    rooms_requiring_cleaning: int
    rooms_being_cleaned: int
    rooms_clean_ready: int
    rooms_out_of_service: int
    pending_tasks: int
    in_progress_tasks: int
    completed_tasks_today: int
    overdue_tasks: int
    as_of: datetime


class HousekeepingHistoryItem(BaseModel):
    id: int
    event_type: str
    actor_user_id: Optional[int] = None
    resource_type: Optional[str] = None
    resource_ref: Optional[str] = None
    outcome: Optional[str] = None
    created_at: datetime


class HousekeepingHistoryResponse(BaseModel):
    items: List[HousekeepingHistoryItem]
    count: int
