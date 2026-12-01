"""Phase 7.5/9.4 — Audit log read-only API.

Phase 9.4 additions:
  - Full filter set (event_type, actor, action category, resource, outcome, date range)
  - Free-text search across event_type / resource_ref / metadata_json
  - Summary stats endpoint (/stats)
  - Server-side pagination with stable ordering
"""
from typing import Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from backend.app.database import get_db
from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.user import User
from backend.app.database.schemas.audit_log import (
    AuditLogListResponse,
    AuditLogResponse,
)
from backend.app.security.dependencies import get_current_user
from backend.app.security.permissions import Permission, has_permission


router = APIRouter(tags=["audit"])

MAX_LIMIT = 200
DEFAULT_LIMIT = 50


# Map friendly "action" categories to event_type prefixes
ACTION_MAP = {
    "create": [
        "confirmation.created",
        "housekeeping.task_created",
        "maintenance.task_created",
        "reception.checked_in",
        "reception.room_assigned",
    ],
    "update": [
        "housekeeping.task_assigned",
        "maintenance.task_assigned",
        "confirmation.approved",
    ],
    "cancel": [
        "confirmation.rejected",
        "confirmation.expired",
    ],
    "complete": [
        "housekeeping.task_completed",
        "maintenance.task_completed",
        "confirmation.executed",
        "reception.checked_out",
    ],
    "fail": [
        "confirmation.failed",
    ],
}


def _require_audit_access(user: User) -> None:
    if not has_permission(user.role, Permission.REPORT_VIEW.value):
        raise HTTPException(status_code=403, detail="Audit access denied")


def _scoped_query(db: Session, user: User):
    if user.hotel_id is None:
        raise HTTPException(status_code=403, detail="Audit access requires a hotel-scoped user")
    return db.query(AuditLog).filter(AuditLog.hotel_id == user.hotel_id)


@router.get("/stats")
async def audit_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Summary counts for the audit dashboard."""
    _require_audit_access(current_user)
    base = _scoped_query(db, current_user)

    now = datetime.utcnow()
    today_start = datetime.combine(now.date(), datetime.min.time())
    week_ago = now - timedelta(days=7)

    total = base.count()
    last_24h = base.filter(AuditLog.created_at >= today_start).count()
    last_7_days = base.filter(AuditLog.created_at >= week_ago).count()
    distinct_actors = base.filter(AuditLog.actor_user_id.isnot(None)).with_entities(
        func.count(func.distinct(AuditLog.actor_user_id))
    ).scalar() or 0

    return {
        "total": total,
        "last_24h": last_24h,
        "last_7_days": last_7_days,
        "distinct_actors": distinct_actors,
    }


@router.get("", response_model=AuditLogListResponse)
async def list_audit_logs(
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
    event_type: Optional[str] = Query(default=None),
    actor_user_id: Optional[int] = Query(default=None, gt=0),
    confirmation_id: Optional[int] = Query(default=None, gt=0),
    resource_type: Optional[str] = Query(default=None),
    resource_ref: Optional[str] = Query(default=None),
    outcome: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None, description="create|update|cancel|complete|fail"),
    q: Optional[str] = Query(default=None, description="Search event_type/resource_ref/metadata"),
    since: Optional[datetime] = Query(default=None),
    until: Optional[datetime] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List audit records with full filtering and pagination."""
    _require_audit_access(current_user)
    q_obj = _scoped_query(db, current_user)

    if event_type:
        q_obj = q_obj.filter(AuditLog.event_type == event_type)
    if actor_user_id is not None:
        q_obj = q_obj.filter(AuditLog.actor_user_id == actor_user_id)
    if confirmation_id is not None:
        q_obj = q_obj.filter(AuditLog.confirmation_id == confirmation_id)
    if resource_type:
        q_obj = q_obj.filter(AuditLog.resource_type == resource_type)
    if resource_ref:
        q_obj = q_obj.filter(AuditLog.resource_ref == resource_ref)
    if outcome:
        q_obj = q_obj.filter(AuditLog.outcome == outcome)
    if since is not None:
        q_obj = q_obj.filter(AuditLog.created_at >= since)
    if until is not None:
        q_obj = q_obj.filter(AuditLog.created_at <= until)

    if action and action in ACTION_MAP:
        prefixes = ACTION_MAP[action]
        q_obj = q_obj.filter(or_(*[AuditLog.event_type.like(f"{p}%") for p in prefixes]))

    if q:
        needle = f"%{q}%"
        q_obj = q_obj.filter(or_(
            AuditLog.event_type.ilike(needle),
            AuditLog.resource_ref.ilike(needle),
            AuditLog.metadata_json.ilike(needle),
        ))

    total = q_obj.count()
    rows = (
        q_obj.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return AuditLogListResponse(
        items=[AuditLogResponse.model_validate(r) for r in rows],
        count=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{audit_id}", response_model=AuditLogResponse)
async def get_audit_log(
    audit_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get single audit record (admin/manager only, own hotel)."""
    _require_audit_access(current_user)
    row = _scoped_query(db, current_user).filter(AuditLog.id == audit_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Audit record not found")
    return AuditLogResponse.model_validate(row)
