"""Phase 8.3 — Maintenance Dashboard & History schemas."""
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel

class MaintenanceDashboardResponse(BaseModel):
    total_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    completed_tasks_today: int
    urgent_tasks: int
    rooms_in_maintenance: int
    as_of: datetime

class MaintenanceHistoryItem(BaseModel):
    id: int
    event_type: str
    actor_user_id: Optional[int] = None
    resource_type: Optional[str] = None
    resource_ref: Optional[str] = None
    outcome: Optional[str] = None
    created_at: datetime

class MaintenanceHistoryResponse(BaseModel):
    items: List[MaintenanceHistoryItem]
    count: int
