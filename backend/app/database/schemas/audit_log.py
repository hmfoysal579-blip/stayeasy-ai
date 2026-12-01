"""Phase 7.5 — AuditLog Pydantic schemas."""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel


class AuditLogResponse(BaseModel):
    id: int
    hotel_id: Optional[int] = None
    actor_user_id: Optional[int] = None
    event_type: str
    tool_name: Optional[str] = None
    resource_type: Optional[str] = None
    resource_ref: Optional[str] = None
    confirmation_id: Optional[int] = None
    outcome: Optional[str] = None
    metadata_json: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AuditLogListResponse(BaseModel):
    items: List[AuditLogResponse]
    count: int
    limit: int
    offset: int
