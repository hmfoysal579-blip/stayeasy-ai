"""Maintenance API endpoints (Phase 8.3)"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.user import User
from backend.app.database.schemas.maintenance_task import (
    MaintenanceTaskCreate,
    MaintenanceTaskUpdate,
    MaintenanceTaskResponse,
)
from backend.app.security.permission_dependencies import require_permission
from backend.app.db_helpers.notify import queue_role_notification
from backend.app.audit.service import record_event
from backend.app.database.schemas.maintenance import (
    MaintenanceDashboardResponse,
    MaintenanceHistoryResponse,
)
from backend.app.maintenance.service import (
    get_dashboard as _get_maint_dashboard,
    get_history as _get_maint_history,
)
from backend.app.maintenance.exceptions import MaintenanceError


router = APIRouter(tags=["maintenance"])


def _visible(query, current_user: User):
    if current_user.hotel_id is not None:
        return query.filter(MaintenanceTask.hotel_id == current_user.hotel_id)
    return query


def _serialize(task, room_number):
    return MaintenanceTaskResponse(
        id=task.id,
        hotel_id=task.hotel_id,
        room_id=task.room_id,
        room_number=room_number,
        assigned_user_id=task.assigned_user_id,
        status=task.status,
        priority=task.priority,
        notes=task.notes,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.get("/dashboard", response_model=MaintenanceDashboardResponse)
async def maintenance_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("maintenance.view")),
):
    """Get KPI metrics for the Maintenance dashboard."""
    try:
        data = _get_maint_dashboard(db, current_user)
    except MaintenanceError as exc:
        raise HTTPException(status_code=403 if exc.code == "hotel_required" else 400, detail=exc.message) from None
    return MaintenanceDashboardResponse(**data)


@router.post("", response_model=MaintenanceTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    task_data: MaintenanceTaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("maintenance.update")),
):
    """Create a maintenance task."""
    hq = db.query(Hotel).filter(Hotel.id == task_data.hotel_id, Hotel.is_active == True)
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    hotel = hq.first()
    if not hotel:
        raise HTTPException(status_code=404, detail="Hotel not found")

    room = db.query(Room).filter(Room.id == task_data.room_id, Room.is_active == True).first()
    if not room or room.hotel_id != task_data.hotel_id:
        raise HTTPException(status_code=404, detail="Room not found")

    if task_data.assigned_user_id is not None:
        assignee = db.query(User).filter(User.id == task_data.assigned_user_id, User.is_active == True).first()
        if not assignee:
            raise HTTPException(status_code=404, detail="Assigned user not found")

    db_task = MaintenanceTask(
        hotel_id=task_data.hotel_id,
        room_id=task_data.room_id,
        assigned_user_id=task_data.assigned_user_id,
        status=task_data.status or "pending",
        priority=task_data.priority or "normal",
        notes=task_data.notes,
    )

    try:
        db.add(db_task)
        db.flush()
        record_event(
            db,
            event_type="maintenance.task_created",
            actor_user=current_user,
            hotel_id=task_data.hotel_id,
            resource_type="maintenance_task",
            resource_ref=str(db_task.id),
            outcome="pending",
            metadata={"room_id": room.id, "priority": db_task.priority},
        )
        # Phase 9.3: notify maintenance staff of new task
        _prio = (db_task.priority or "normal").lower()
        _title = "URGENT maintenance task" if _prio in ("urgent", "high") else "New maintenance task"
        queue_role_notification(
            db, task_data.hotel_id, "maintenance",
            _title,
            db_task.notes or f"Room {room.room_number}",
            "maintenance",
            "urgent" if _prio == "urgent" else "high" if _prio == "high" else "normal",
        )
        if _prio in ("urgent", "high"):
            queue_role_notification(
                db, task_data.hotel_id, "manager",
                _title,
                db_task.notes or f"Room {room.room_number}",
                "maintenance",
                "high",
            )
        db.commit()
        db.refresh(db_task)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create task")

    return _serialize(db_task, room.room_number)


@router.get("", response_model=List[MaintenanceTaskResponse])
async def list_tasks(
    hotel_id: Optional[int] = Query(None),
    room_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    assigned_user_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("maintenance.view")),
):
    """List maintenance tasks."""
    q = db.query(MaintenanceTask, Room.room_number).join(Room, MaintenanceTask.room_id == Room.id)
    if current_user.hotel_id is not None:
        q = q.filter(MaintenanceTask.hotel_id == current_user.hotel_id)
    elif hotel_id is not None:
        q = q.filter(MaintenanceTask.hotel_id == hotel_id)
    
    if room_id is not None: q = q.filter(MaintenanceTask.room_id == room_id)
    if status_filter is not None: q = q.filter(MaintenanceTask.status == status_filter)
    if assigned_user_id is not None: q = q.filter(MaintenanceTask.assigned_user_id == assigned_user_id)
    return [_serialize(t, rn) for t, rn in q.all()]


@router.get("/{task_id}", response_model=MaintenanceTaskResponse)
async def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("maintenance.view")),
):
    q = db.query(MaintenanceTask, Room.room_number).join(Room, MaintenanceTask.room_id == Room.id).filter(MaintenanceTask.id == task_id)
    if current_user.hotel_id is not None:
        q = q.filter(MaintenanceTask.hotel_id == current_user.hotel_id)
    row = q.first()
    if not row:
        raise HTTPException(status_code=404, detail="Maintenance task not found")
    task, room_number = row
    return _serialize(task, room_number)


@router.put("/{task_id}", response_model=MaintenanceTaskResponse)
async def update_task(
    task_id: int,
    task_data: MaintenanceTaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("maintenance.update")),
):
    """Update a maintenance task."""
    q = db.query(MaintenanceTask).filter(MaintenanceTask.id == task_id)
    if current_user.hotel_id is not None:
        q = q.filter(MaintenanceTask.hotel_id == current_user.hotel_id)
    task = q.first()
    if not task:
        raise HTTPException(status_code=404, detail="Maintenance task not found")

    update_data = task_data.model_dump(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("hotel_id", None)
    update_data.pop("room_id", None)

    if "assigned_user_id" in update_data and update_data["assigned_user_id"] is not None:
        assignee = db.query(User).filter(User.id == update_data["assigned_user_id"], User.is_active == True).first()
        if not assignee:
            raise HTTPException(status_code=404, detail="Assigned user not found")

    old_status = task.status
    old_assigned = task.assigned_user_id

    for field, value in update_data.items():
        setattr(task, field, value)

    try:
        if task.status != old_status and task.status == "completed":
            record_event(
                db, event_type="maintenance.task_completed", actor_user=current_user,
                hotel_id=task.hotel_id, resource_type="maintenance_task",
                resource_ref=str(task.id), outcome="completed"
            )
        if task.assigned_user_id != old_assigned:
            record_event(
                db, event_type="maintenance.task_assigned", actor_user=current_user,
                hotel_id=task.hotel_id, resource_type="maintenance_task",
                resource_ref=str(task.id), outcome="assigned",
                metadata={"assigned_to": task.assigned_user_id}
            )
        db.commit()
        db.refresh(task)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to update task")

    room = db.query(Room).filter(Room.id == task.room_id).first()
    return _serialize(task, room.room_number if room else None)


@router.get("/{task_id}/history", response_model=MaintenanceHistoryResponse)
async def maintenance_task_history(
    task_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("maintenance.view")),
):
    """Fetch history for a specific maintenance task."""
    q = db.query(MaintenanceTask).filter(MaintenanceTask.id == task_id)
    if current_user.hotel_id is not None:
        q = q.filter(MaintenanceTask.hotel_id == current_user.hotel_id)
    task = q.first()
    if not task:
        raise HTTPException(status_code=404, detail="Maintenance task not found")
    
    try:
        data = _get_maint_history(db, current_user, limit=limit, resource_type="maintenance_task", resource_ref=str(task_id))
    except MaintenanceError as exc:
        raise HTTPException(status_code=403 if exc.code == "hotel_required" else 400, detail=exc.message) from None
    return MaintenanceHistoryResponse(**data)
