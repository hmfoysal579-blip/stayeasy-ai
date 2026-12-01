"""Phase 8.3 — Maintenance service."""
from datetime import datetime, time
from sqlalchemy import func
from sqlalchemy.orm import Session
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.room import Room
from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.user import User
from backend.app.maintenance.exceptions import MaintenanceError

def _require_hotel(current_user: User) -> int:
    if current_user.hotel_id is None:
        raise MaintenanceError("hotel_required", "Hotel-scoped user required")
    return current_user.hotel_id

def _start_of_today() -> datetime:
    return datetime.combine(datetime.utcnow().date(), time.min)

def get_dashboard(db: Session, current_user: User) -> dict:
    hotel_id = _require_hotel(current_user)
    today_start = _start_of_today()

    total_tasks = db.query(func.count(MaintenanceTask.id)).filter(MaintenanceTask.hotel_id == hotel_id).scalar() or 0
    pending_tasks = db.query(func.count(MaintenanceTask.id)).filter(MaintenanceTask.hotel_id == hotel_id, MaintenanceTask.status == "pending").scalar() or 0
    in_progress_tasks = db.query(func.count(MaintenanceTask.id)).filter(MaintenanceTask.hotel_id == hotel_id, MaintenanceTask.status == "in_progress").scalar() or 0
    
    completed_tasks_today = db.query(func.count(MaintenanceTask.id)).filter(
        MaintenanceTask.hotel_id == hotel_id,
        MaintenanceTask.status == "completed",
        MaintenanceTask.updated_at >= today_start
    ).scalar() or 0

    urgent_tasks = db.query(func.count(MaintenanceTask.id)).filter(
        MaintenanceTask.hotel_id == hotel_id,
        MaintenanceTask.priority.in_(("high", "urgent")),
        MaintenanceTask.status != "completed"
    ).scalar() or 0

    rooms_in_maintenance = db.query(func.count(Room.id)).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
        Room.status.in_(("maintenance", "out_of_service"))
    ).scalar() or 0

    return {
        "total_tasks": total_tasks,
        "pending_tasks": pending_tasks,
        "in_progress_tasks": in_progress_tasks,
        "completed_tasks_today": completed_tasks_today,
        "urgent_tasks": urgent_tasks,
        "rooms_in_maintenance": rooms_in_maintenance,
        "as_of": datetime.utcnow()
    }

def get_history(db: Session, current_user: User, limit: int = 50, resource_type: str = None, resource_ref: str = None) -> dict:
    hotel_id = _require_hotel(current_user)
    limit = max(1, min(limit, 100))
    q = db.query(AuditLog).filter(
        AuditLog.hotel_id == hotel_id,
        AuditLog.event_type.like("maintenance.%")
    )
    if resource_type: q = q.filter(AuditLog.resource_type == resource_type)
    if resource_ref: q = q.filter(AuditLog.resource_ref == resource_ref)
    
    total = q.count()
    rows = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
    return {
        "items": [{"id": r.id, "event_type": r.event_type, "actor_user_id": r.actor_user_id, "resource_type": r.resource_type, "resource_ref": r.resource_ref, "outcome": r.outcome, "created_at": r.created_at} for r in rows],
        "count": total
    }
