"""Phase 7.3 — Action tool definitions.

Handlers are only reachable via direct internal Python calls (tests, future
Phase 7.4 confirmation endpoint). The AI-originated path (executor /
orchestrator) rejects ACTION category — see executor.execute_tool_call.
"""
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory, ToolDefinition


ALLOWED_ROOM_STATUSES = {
    "available", "occupied", "reserved", "maintenance", "out_of_service",
}
ALLOWED_TASK_STATUSES = {"pending", "in_progress", "completed"}
ALLOWED_PRIORITIES = {"low", "normal", "high", "urgent"}


def _check_task_status(v):
    if v is None:
        return v
    if v not in ALLOWED_TASK_STATUSES:
        raise ValueError(
            f"status must be one of: {sorted(ALLOWED_TASK_STATUSES)}"
        )
    return v


def _check_priority(v):
    if v is None:
        return v
    if v not in ALLOWED_PRIORITIES:
        raise ValueError(
            f"priority must be one of: {sorted(ALLOWED_PRIORITIES)}"
        )
    return v


# ---------- Args models ----------

class RoomStatusUpdateArgs(BaseModel):
    model_config = {"extra": "forbid"}
    room_number: str = Field(min_length=1, max_length=50)
    status: str

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v not in ALLOWED_ROOM_STATUSES:
            raise ValueError(
                f"status must be one of: {sorted(ALLOWED_ROOM_STATUSES)}"
            )
        return v


class HousekeepingTaskCreateArgs(BaseModel):
    model_config = {"extra": "forbid"}
    room_number: str = Field(min_length=1, max_length=50)
    status: Optional[str] = None
    priority: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        return _check_task_status(v)

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _check_priority(v)


class HousekeepingTaskUpdateArgs(BaseModel):
    model_config = {"extra": "forbid"}
    task_id: int = Field(gt=0)
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_user_id: Optional[int] = Field(None, gt=0)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        return _check_task_status(v)

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _check_priority(v)

    @model_validator(mode="after")
    def _require_one(self):
        if (self.status is None and self.priority is None
                and self.assigned_user_id is None and self.notes is None):
            raise ValueError("at least one field must be provided")
        return self


class MaintenanceRequestCreateArgs(BaseModel):
    model_config = {"extra": "forbid"}
    room_number: str = Field(min_length=1, max_length=50)
    priority: str = "normal"
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _check_priority(v)


class MaintenanceRequestUpdateArgs(BaseModel):
    model_config = {"extra": "forbid"}
    task_id: int = Field(gt=0)
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_user_id: Optional[int] = Field(None, gt=0)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        return _check_task_status(v)

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        return _check_priority(v)

    @model_validator(mode="after")
    def _require_one(self):
        if (self.status is None and self.priority is None
                and self.assigned_user_id is None and self.notes is None):
            raise ValueError("at least one field must be provided")
        return self


# ---------- Helpers ----------

def _resolve_room(db: Session, current_user: User, room_number: str):
    return db.query(Room).filter(
        Room.hotel_id == current_user.hotel_id,
        Room.room_number == room_number,
        Room.is_active == True,
    ).first()


def _user_in_hotel(db: Session, hotel_id: int, user_id: int):
    return db.query(User).filter(
        User.id == user_id,
        User.hotel_id == hotel_id,
        User.is_active == True,
    ).first()


# ---------- Handlers ----------

def handle_room_status_update(db: Session, current_user: User,
                               room_number: str, status: str):
    room = _resolve_room(db, current_user, room_number)
    if room is None:
        return {"updated": False, "reason": "room_not_found",
                "room_number": room_number}
    prev = room.status
    room.status = status
    db.commit()
    db.refresh(room)
    return {"updated": True, "room_number": room.room_number,
            "previous_status": prev, "status": room.status}


def handle_housekeeping_task_create(db: Session, current_user: User,
                                     room_number: str,
                                     status: Optional[str] = None,
                                     priority: Optional[str] = None,
                                     notes: Optional[str] = None):
    room = _resolve_room(db, current_user, room_number)
    if room is None:
        return {"created": False, "reason": "room_not_found",
                "room_number": room_number}
    task = HousekeepingTask(
        hotel_id=current_user.hotel_id,
        room_id=room.id,
        status=status or "pending",
        priority=priority or "normal",
        notes=notes,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return {"created": True, "task_id": task.id,
            "room_number": room.room_number,
            "status": task.status, "priority": task.priority}


def handle_housekeeping_task_update(db: Session, current_user: User,
                                     task_id: int, status: Optional[str],
                                     priority: Optional[str],
                                     assigned_user_id: Optional[int],
                                     notes: Optional[str]):
    task = db.query(HousekeepingTask).filter(
        HousekeepingTask.hotel_id == current_user.hotel_id,
        HousekeepingTask.id == task_id,
    ).first()
    if task is None:
        return {"updated": False, "reason": "task_not_found",
                "task_id": task_id}
    if assigned_user_id is not None:
        if _user_in_hotel(db, current_user.hotel_id, assigned_user_id) is None:
            return {"updated": False, "reason": "invalid_assignee",
                    "task_id": task_id}
    if status is not None:
        task.status = status
    if priority is not None:
        task.priority = priority
    if assigned_user_id is not None:
        task.assigned_user_id = assigned_user_id
    if notes is not None:
        task.notes = notes
    db.commit()
    db.refresh(task)
    return {"updated": True, "task_id": task.id,
            "status": task.status, "priority": task.priority}


def handle_maintenance_request_create(db: Session, current_user: User,
                                       room_number: str, priority: str,
                                       notes: Optional[str]):
    room = _resolve_room(db, current_user, room_number)
    if room is None:
        return {"created": False, "reason": "room_not_found",
                "room_number": room_number}
    task = MaintenanceTask(
        hotel_id=current_user.hotel_id,
        room_id=room.id,
        status="pending",
        priority=priority,
        notes=notes,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return {"created": True, "task_id": task.id,
            "room_number": room.room_number,
            "status": task.status, "priority": task.priority}


def handle_maintenance_request_update(db: Session, current_user: User,
                                       task_id: int, status: Optional[str],
                                       priority: Optional[str],
                                       assigned_user_id: Optional[int],
                                       notes: Optional[str]):
    task = db.query(MaintenanceTask).filter(
        MaintenanceTask.hotel_id == current_user.hotel_id,
        MaintenanceTask.id == task_id,
    ).first()
    if task is None:
        return {"updated": False, "reason": "task_not_found",
                "task_id": task_id}
    if assigned_user_id is not None:
        if _user_in_hotel(db, current_user.hotel_id, assigned_user_id) is None:
            return {"updated": False, "reason": "invalid_assignee",
                    "task_id": task_id}
    if status is not None:
        task.status = status
    if priority is not None:
        task.priority = priority
    if assigned_user_id is not None:
        task.assigned_user_id = assigned_user_id
    if notes is not None:
        task.notes = notes
    db.commit()
    db.refresh(task)
    return {"updated": True, "task_id": task.id,
            "status": task.status, "priority": task.priority}


# ---------- Registration ----------

_ACTIONS = [
    ToolDefinition(
        name="room_status_update",
        description="Update a room's operational status. Requires human confirmation.",
        category=ToolCategory.ACTION,
        args_model=RoomStatusUpdateArgs,
        handler=handle_room_status_update,
    ),
    ToolDefinition(
        name="housekeeping_task_create",
        description="Create a housekeeping task for a room. Requires human confirmation.",
        category=ToolCategory.ACTION,
        args_model=HousekeepingTaskCreateArgs,
        handler=handle_housekeeping_task_create,
    ),
    ToolDefinition(
        name="housekeeping_task_update",
        description="Update a housekeeping task. Requires human confirmation.",
        category=ToolCategory.ACTION,
        args_model=HousekeepingTaskUpdateArgs,
        handler=handle_housekeeping_task_update,
    ),
    ToolDefinition(
        name="maintenance_request_create",
        description="Create a maintenance request for a room. Requires human confirmation.",
        category=ToolCategory.ACTION,
        args_model=MaintenanceRequestCreateArgs,
        handler=handle_maintenance_request_create,
    ),
    ToolDefinition(
        name="maintenance_request_update",
        description="Update a maintenance request. Requires human confirmation.",
        category=ToolCategory.ACTION,
        args_model=MaintenanceRequestUpdateArgs,
        handler=handle_maintenance_request_update,
    ),
]


def register_action_tools() -> None:
    for d in _ACTIONS:
        try:
            tool_registry.register(d)
        except Exception:
            pass  # already registered
