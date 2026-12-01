"""Housekeeping API endpoints"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.user import User
from backend.app.database.schemas.housekeeping_task import (
    HousekeepingTaskCreate,
    HousekeepingTaskUpdate,
    HousekeepingTaskResponse,
)
from backend.app.security.permission_dependencies import require_permission
from backend.app.audit.service import record_event
from backend.app.database.schemas.housekeeping import (
    HousekeepingDashboardResponse,
    HousekeepingHistoryResponse,
)
from backend.app.housekeeping.service import (
    get_dashboard as _get_hk_dashboard,
    get_history as _get_hk_history,
)
from backend.app.housekeeping.exceptions import HousekeepingError


router = APIRouter(tags=["housekeeping"])


def _visible(query, current_user: User):
    """Scope query to caller's hotel if scoped."""
    if current_user.hotel_id is not None:
        return query.filter(HousekeepingTask.hotel_id == current_user.hotel_id)
    return query


def _serialize(task, room_number):
    return HousekeepingTaskResponse(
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


@router.post("", response_model=HousekeepingTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    task_data: HousekeepingTaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.update")),
):
    """Create a housekeeping task."""
    # Hotel must exist, be active, and be visible to caller
    hq = db.query(Hotel).filter(
        Hotel.id == task_data.hotel_id, Hotel.is_active == True
    )
    hq = _visible(hq, current_user) if False else hq  # hotels have is_active; scope separately
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    hotel = hq.first()
    if not hotel:
        raise HTTPException(status_code=404, detail="Hotel not found")

    # Room must exist, be active, and belong to the hotel
    room = db.query(Room).filter(
        Room.id == task_data.room_id, Room.is_active == True
    ).first()
    if not room or room.hotel_id != task_data.hotel_id:
        raise HTTPException(status_code=404, detail="Room not found")

    # If assigned_user_id is provided, the user must exist and be active
    if task_data.assigned_user_id is not None:
        assignee = db.query(User).filter(
            User.id == task_data.assigned_user_id, User.is_active == True
        ).first()
        if not assignee:
            raise HTTPException(status_code=404, detail="Assigned user not found")

    db_task = HousekeepingTask(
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
            event_type="housekeeping.task_created",
            actor_user=current_user,
            hotel_id=task_data.hotel_id,
            resource_type="housekeeping_task",
            resource_ref=str(db_task.id),
            outcome="pending",
            metadata={"room_number": room.room_number, "priority": db_task.priority},
        )
        db.commit()
        db.refresh(db_task)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create task")

    return _serialize(db_task, room.room_number)


@router.get("", response_model=List[HousekeepingTaskResponse])
async def list_tasks(
    hotel_id: Optional[int] = Query(None),
    room_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    assigned_user_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.view")),
):
    """List housekeeping tasks. Scoped users see only their hotel."""
    q = db.query(HousekeepingTask, Room.room_number).join(
        Room, HousekeepingTask.room_id == Room.id
    )
    if current_user.hotel_id is not None:
        q = q.filter(HousekeepingTask.hotel_id == current_user.hotel_id)
    elif hotel_id is not None:
        q = q.filter(HousekeepingTask.hotel_id == hotel_id)
    if room_id is not None:
        q = q.filter(HousekeepingTask.room_id == room_id)
    if status_filter is not None:
        q = q.filter(HousekeepingTask.status == status_filter)
    if assigned_user_id is not None:
        q = q.filter(HousekeepingTask.assigned_user_id == assigned_user_id)
    return [_serialize(t, rn) for t, rn in q.all()]


@router.get("/dashboard", response_model=HousekeepingDashboardResponse)
async def housekeeping_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.view")),
):
    """Aggregate dashboard: room + task counts for the authenticated hotel."""
    try:
        data = _get_hk_dashboard(db, current_user)
    except HousekeepingError as exc:
        code = 403 if exc.code == "hotel_required" else 400
        raise HTTPException(status_code=code, detail=exc.message) from None
    return HousekeepingDashboardResponse(**data)


@router.get("/history", response_model=HousekeepingHistoryResponse)
async def housekeeping_general_history(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.view")),
):
    """General housekeeping audit history for this hotel (all tasks)."""
    try:
        data = _get_hk_history(db, current_user, limit=limit)
    except HousekeepingError as exc:
        code = 403 if exc.code == "hotel_required" else 400
        raise HTTPException(status_code=code, detail=exc.message) from None
    return HousekeepingHistoryResponse(**data)


@router.get("/{task_id}", response_model=HousekeepingTaskResponse)
async def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.view")),
):
    q = db.query(HousekeepingTask, Room.room_number).join(
        Room, HousekeepingTask.room_id == Room.id
    ).filter(HousekeepingTask.id == task_id)
    if current_user.hotel_id is not None:
        q = q.filter(HousekeepingTask.hotel_id == current_user.hotel_id)
    row = q.first()
    if not row:
        raise HTTPException(status_code=404, detail="Housekeeping task not found")
    task, room_number = row
    return _serialize(task, room_number)


@router.put("/{task_id}", response_model=HousekeepingTaskResponse)
async def update_task(
    task_id: int,
    task_data: HousekeepingTaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.update")),
):
    """Update a housekeeping task (status, assignment, priority, notes)."""
    q = db.query(HousekeepingTask).filter(HousekeepingTask.id == task_id)
    if current_user.hotel_id is not None:
        q = q.filter(HousekeepingTask.hotel_id == current_user.hotel_id)
    task = q.first()
    if not task:
        raise HTTPException(status_code=404, detail="Housekeeping task not found")

    update_data = task_data.model_dump(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("hotel_id", None)
    update_data.pop("room_id", None)

    if "assigned_user_id" in update_data and update_data["assigned_user_id"] is not None:
        assignee = db.query(User).filter(
            User.id == update_data["assigned_user_id"], User.is_active == True
        ).first()
        if not assignee:
            raise HTTPException(status_code=404, detail="Assigned user not found")

    old_status = task.status
    old_assigned_user_id = task.assigned_user_id

    for field, value in update_data.items():
        setattr(task, field, value)

    try:
        if task.status != old_status and task.status == "completed":
            record_event(
                db,
                event_type="housekeeping.task_completed",
                actor_user=current_user,
                hotel_id=task.hotel_id,
                resource_type="housekeeping_task",
                resource_ref=str(task.id),
                outcome="completed",
            )
        if task.assigned_user_id != old_assigned_user_id:
            record_event(
                db,
                event_type="housekeeping.task_assigned",
                actor_user=current_user,
                hotel_id=task.hotel_id,
                resource_type="housekeeping_task",
                resource_ref=str(task.id),
                outcome="assigned",
                metadata={"task_id": task.id},
            )
        db.commit()
        db.refresh(task)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to update task")

    room = db.query(Room).filter(Room.id == task.room_id).first()
    return _serialize(task, room.room_number if room else None)

@router.get("/{task_id}/history", response_model=HousekeepingHistoryResponse)
async def housekeeping_task_history(
    task_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.view")),
):
    """Per-task audit history. Verifies task ownership before returning events."""
    q = db.query(HousekeepingTask).filter(HousekeepingTask.id == task_id)
    if current_user.hotel_id is not None:
        q = q.filter(HousekeepingTask.hotel_id == current_user.hotel_id)
    task = q.first()
    if not task:
        raise HTTPException(status_code=404, detail="Housekeeping task not found")
    try:
        data = _get_hk_history(
            db, current_user,
            limit=limit,
            resource_type="housekeeping_task",
            resource_ref=str(task_id),
        )
    except HousekeepingError as exc:
        code = 403 if exc.code == "hotel_required" else 400
        raise HTTPException(status_code=code, detail=exc.message) from None
    return HousekeepingHistoryResponse(**data)
