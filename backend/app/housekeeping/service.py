"""Phase 8.2 — Housekeeping service.

All operations take an authenticated current_user and derive hotel scope
from current_user.hotel_id. Never trust client-supplied hotel_id.

Dashboard room/task categories are DERIVED from the combination of room
status and task status — no new room statuses, no new columns.

Definitions:
  rooms_requiring_cleaning  = active rooms with >=1 task(status=pending)
  rooms_being_cleaned       = active rooms with >=1 task(status=in_progress)
  rooms_clean_ready         = active rooms, status=available, no active task
  rooms_out_of_service      = active rooms, status=out_of_service
  pending_tasks             = task count, status=pending, hotel-scoped
  in_progress_tasks         = task count, status=in_progress, hotel-scoped
  completed_tasks_today     = task count, status=completed, updated_at >= today (UTC)
  overdue_tasks             = task count, status in (pending,in_progress), created_at < today (UTC)
"""
import logging
from datetime import datetime, time
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.database.models.audit_log import AuditLog
from backend.app.housekeeping.exceptions import HousekeepingError


logger = logging.getLogger(__name__)


def _require_hotel(current_user: User) -> int:
    if current_user.hotel_id is None:
        raise HousekeepingError(
            "hotel_required",
            "Housekeeping operations require a hotel-scoped user",
        )
    return current_user.hotel_id


def _start_of_today() -> datetime:
    return datetime.combine(datetime.utcnow().date(), time.min)


def get_dashboard(db: Session, current_user: User) -> dict:
    """Aggregate real counts from rooms + housekeeping_tasks for this hotel."""
    hotel_id = _require_hotel(current_user)
    today_start = _start_of_today()

    # Active rooms in this hotel
    active_room_q = db.query(Room.id).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
    )

    total_rooms = active_room_q.count()

    # Room categories derived from task status
    requiring_cleaning_room_ids = {
        row[0] for row in db.query(HousekeepingTask.room_id).filter(
            HousekeepingTask.hotel_id == hotel_id,
            HousekeepingTask.status == "pending",
        ).distinct().all()
    }
    being_cleaned_room_ids = {
        row[0] for row in db.query(HousekeepingTask.room_id).filter(
            HousekeepingTask.hotel_id == hotel_id,
            HousekeepingTask.status == "in_progress",
        ).distinct().all()
    }

    rooms_requiring_cleaning = len(requiring_cleaning_room_ids)
    rooms_being_cleaned = len(being_cleaned_room_ids)

    # Clean-ready: room available AND no active task
    active_task_room_ids = requiring_cleaning_room_ids | being_cleaned_room_ids
    clean_q = db.query(func.count(Room.id)).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
        Room.status == "available",
    )
    if active_task_room_ids:
        clean_q = clean_q.filter(~Room.id.in_(active_task_room_ids))
    rooms_clean_ready = clean_q.scalar() or 0

    # Out of service: room-level status (independent of tasks)
    rooms_out_of_service = db.query(func.count(Room.id)).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
        Room.status == "out_of_service",
    ).scalar() or 0

    # Task counts
    pending_tasks = db.query(func.count(HousekeepingTask.id)).filter(
        HousekeepingTask.hotel_id == hotel_id,
        HousekeepingTask.status == "pending",
    ).scalar() or 0

    in_progress_tasks = db.query(func.count(HousekeepingTask.id)).filter(
        HousekeepingTask.hotel_id == hotel_id,
        HousekeepingTask.status == "in_progress",
    ).scalar() or 0

    completed_tasks_today = db.query(func.count(HousekeepingTask.id)).filter(
        HousekeepingTask.hotel_id == hotel_id,
        HousekeepingTask.status == "completed",
        HousekeepingTask.updated_at >= today_start,
    ).scalar() or 0

    overdue_tasks = db.query(func.count(HousekeepingTask.id)).filter(
        HousekeepingTask.hotel_id == hotel_id,
        HousekeepingTask.status.in_(("pending", "in_progress")),
        HousekeepingTask.created_at < today_start,
    ).scalar() or 0

    return {
        "total_rooms": total_rooms,
        "rooms_requiring_cleaning": rooms_requiring_cleaning,
        "rooms_being_cleaned": rooms_being_cleaned,
        "rooms_clean_ready": rooms_clean_ready,
        "rooms_out_of_service": rooms_out_of_service,
        "pending_tasks": pending_tasks,
        "in_progress_tasks": in_progress_tasks,
        "completed_tasks_today": completed_tasks_today,
        "overdue_tasks": overdue_tasks,
        "as_of": datetime.utcnow(),
    }


def get_history(
    db: Session,
    current_user: User,
    limit: int = 50,
    resource_type: Optional[str] = None,
    resource_ref: Optional[str] = None,
) -> dict:
    """Return audit events with event_type LIKE 'housekeeping.%' for this hotel.

    Optional resource_type / resource_ref filters narrow to a specific task.
    """
    hotel_id = _require_hotel(current_user)
    limit = max(1, min(limit, 100))

    q = db.query(AuditLog).filter(
        AuditLog.hotel_id == hotel_id,
        AuditLog.event_type.like("housekeeping.%"),
    )
    if resource_type:
        q = q.filter(AuditLog.resource_type == resource_type)
    if resource_ref:
        q = q.filter(AuditLog.resource_ref == resource_ref)
    total = q.count()
    rows = (
        q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "event_type": r.event_type,
                "actor_user_id": r.actor_user_id,
                "resource_type": r.resource_type,
                "resource_ref": r.resource_ref,
                "outcome": r.outcome,
                "created_at": r.created_at,
            }
            for r in rows
        ],
        "count": total,
    }
