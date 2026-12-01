"""Phase 7.4 — Tool confirmation Pydantic schemas."""
from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class ConfirmationSummary(BaseModel):
    """Server-built human-readable summary of the proposed action."""
    title: str
    changes: List[Dict[str, Any]] = Field(default_factory=list)


class ConfirmationResponse(BaseModel):
    """Public view of a confirmation — no internal IDs, no raw args."""
    id: int
    tool_name: str
    status: str
    summary: ConfirmationSummary
    created_at: datetime
    expires_at: Optional[datetime] = None
    decided_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    is_expired: bool = False
    is_pending: bool = False


class ConfirmationListResponse(BaseModel):
    items: List[ConfirmationResponse]
    count: int


class ApproveResponse(BaseModel):
    id: int
    status: str
    message: str
    result: Optional[Dict[str, Any]] = None


class RejectResponse(BaseModel):
    id: int
    status: str
    message: str


class PendingConfirmationRef(BaseModel):
    """Lightweight ref included in chat responses when AI proposes an action."""
    id: int
    tool_name: str
    summary: ConfirmationSummary
    expires_at: Optional[datetime] = None
