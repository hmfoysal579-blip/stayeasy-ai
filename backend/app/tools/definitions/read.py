"""Phase 7.2 — Read-only tool definitions."""
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory, ToolDefinition


# ---------- Args models ----------

class RoomsListArgs(BaseModel):
    model_config = {"extra": "forbid"}
    limit: int = Field(default=20, ge=1, le=50)
    status: Optional[str] = Field(
        default=None,
        pattern="^(available|occupied|maintenance|cleaning)$",
    )


class RoomGetArgs(BaseModel):
    model_config = {"extra": "forbid"}
    room_number: str = Field(min_length=1, max_length=50)


class ReservationsListArgs(BaseModel):
    model_config = {"extra": "forbid"}
    limit: int = Field(default=20, ge=1, le=50)
    status: Optional[str] = Field(
        default=None,
        pattern="^(pending|confirmed|cancelled|completed)$",
    )


class ReservationGetArgs(BaseModel):
    model_config = {"extra": "forbid"}
    reservation_id: int = Field(gt=0)


class TasksListArgs(BaseModel):
    model_config = {"extra": "forbid"}
    limit: int = Field(default=20, ge=1, le=50)
    status: Optional[str] = Field(
        default=None,
        pattern="^(pending|in_progress|completed)$",
    )


# ---------- Helpers ----------

def _room_public(room: Room) -> dict:
    return {
        "room_number": room.room_number,
        "room_type": room.room_type,
        "capacity": room.capacity,
        "floor": room.floor,
        "base_price": float(room.base_price),
        "currency": room.currency,
        "status": room.status,
    }


def _reservation_public(r: Reservation) -> dict:
    return {
        "reservation_id": r.id,
        "room_id": r.room_id,
        "arrival_date": r.arrival_date.isoformat() if r.arrival_date else None,
        "departure_date": r.departure_date.isoformat() if r.departure_date else None,
        "status": r.status,
        "currency": r.currency,
        "total_price": float(r.total_price),
    }


def _task_public(t, room_number_lookup) -> dict:
    return {
        "task_id": t.id,
        "room_id": t.room_id,
        "room_number": room_number_lookup.get(t.room_id),
        "status": t.status,
        "priority": t.priority,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def _room_numbers_for(db: Session, hotel_id: int, room_ids: set) -> dict:
    if not room_ids:
        return {}
    out = {}
    for room in db.query(Room).filter(
        Room.hotel_id == hotel_id, Room.id.in_(room_ids),
    ):
        out[room.id] = room.room_number
    return out


# ---------- Handlers ----------

def handle_rooms_list(db: Session, current_user: User,
                      limit: int, status: Optional[str]):
    q = db.query(Room).filter(
        Room.hotel_id == current_user.hotel_id, Room.is_active == True,
    )
    if status:
        q = q.filter(Room.status == status)
    rooms = q.order_by(Room.room_number).limit(limit).all()
    return {"rooms": [_room_public(r) for r in rooms], "count": len(rooms)}


def handle_room_get(db: Session, current_user: User, room_number: str):
    room = db.query(Room).filter(
        Room.hotel_id == current_user.hotel_id,
        Room.room_number == room_number,
        Room.is_active == True,
    ).first()
    if room is None:
        return {"found": False, "room_number": room_number}
    return {"found": True, "room": _room_public(room)}


def handle_reservations_list(db: Session, current_user: User,
                             limit: int, status: Optional[str]):
    q = db.query(Reservation).filter(
        Reservation.hotel_id == current_user.hotel_id,
    )
    if status:
        q = q.filter(Reservation.status == status)
    rows = q.order_by(Reservation.arrival_date.desc()).limit(limit).all()
    return {
        "reservations": [_reservation_public(r) for r in rows],
        "count": len(rows),
    }


def handle_reservation_get(db: Session, current_user: User, reservation_id: int):
    r = db.query(Reservation).filter(
        Reservation.hotel_id == current_user.hotel_id,
        Reservation.id == reservation_id,
    ).first()
    if r is None:
        return {"found": False, "reservation_id": reservation_id}
    return {"found": True, "reservation": _reservation_public(r)}


def handle_housekeeping_tasks_list(db: Session, current_user: User,
                                   limit: int, status: Optional[str]):
    q = db.query(HousekeepingTask).filter(
        HousekeepingTask.hotel_id == current_user.hotel_id,
    )
    if status:
        q = q.filter(HousekeepingTask.status == status)
    rows = q.order_by(HousekeepingTask.created_at.desc()).limit(limit).all()
    room_numbers = _room_numbers_for(
        db, current_user.hotel_id, {r.room_id for r in rows})
    return {
        "tasks": [_task_public(t, room_numbers) for t in rows],
        "count": len(rows),
    }


def handle_maintenance_tasks_list(db: Session, current_user: User,
                                  limit: int, status: Optional[str]):
    q = db.query(MaintenanceTask).filter(
        MaintenanceTask.hotel_id == current_user.hotel_id,
    )
    if status:
        q = q.filter(MaintenanceTask.status == status)
    rows = q.order_by(MaintenanceTask.created_at.desc()).limit(limit).all()
    room_numbers = _room_numbers_for(
        db, current_user.hotel_id, {r.room_id for r in rows})
    return {
        "tasks": [_task_public(t, room_numbers) for t in rows],
        "count": len(rows),
    }


# ---------- Registration ----------

_DEFINITIONS = [
    ToolDefinition(
        name="rooms_list",
        description="List hotel rooms with operational status (bounded).",
        category=ToolCategory.READ,
        args_model=RoomsListArgs,
        handler=handle_rooms_list,
    ),
    ToolDefinition(
        name="room_get",
        description="Retrieve details for one room by room number.",
        category=ToolCategory.READ,
        args_model=RoomGetArgs,
        handler=handle_room_get,
    ),
    ToolDefinition(
        name="reservations_list",
        description="List recent reservations (bounded, no guest PII).",
        category=ToolCategory.READ,
        args_model=ReservationsListArgs,
        handler=handle_reservations_list,
    ),
    ToolDefinition(
        name="reservation_get",
        description="Retrieve one reservation by ID (no guest PII).",
        category=ToolCategory.READ,
        args_model=ReservationGetArgs,
        handler=handle_reservation_get,
    ),
    ToolDefinition(
        name="housekeeping_tasks_list",
        description="List housekeeping tasks (bounded, notes excluded).",
        category=ToolCategory.READ,
        args_model=TasksListArgs,
        handler=handle_housekeeping_tasks_list,
    ),
    ToolDefinition(
        name="maintenance_tasks_list",
        description="List maintenance tasks (bounded, notes excluded).",
        category=ToolCategory.READ,
        args_model=TasksListArgs,
        handler=handle_maintenance_tasks_list,
    ),
]


def register_read_tools() -> None:
    """Register all read tools. Idempotent."""
    for d in _DEFINITIONS:
        try:
            tool_registry.register(d)
        except Exception:
            pass  # already registered
