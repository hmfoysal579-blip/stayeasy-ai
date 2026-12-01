"""Phase 8.1 — Reception service.

All operations take an authenticated current_user and derive hotel scope
from current_user.hotel_id. Never trust client-supplied hotel_id.
"""
import logging
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.database.models.guest import Guest
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.reception.exceptions import ReceptionError
from backend.app.audit.service import record_event
from backend.app.db_helpers.notify import queue_role_notification


logger = logging.getLogger(__name__)

MAX_SEARCH_RESULTS = 50
DEFAULT_SEARCH_LIMIT = 20


def _today() -> date:
    return date.today()


def _now() -> datetime:
    return datetime.utcnow()


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def get_dashboard(db: Session, current_user: User) -> dict:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    hotel_id = current_user.hotel_id
    today = _today()

    arrivals_today = db.query(Reservation).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.arrival_date == today,
        Reservation.status.in_(("pending", "confirmed")),
        Reservation.checked_in_at.is_(None),
    ).count()

    departures_today = db.query(Reservation).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.departure_date == today,
        Reservation.checked_in_at.isnot(None),
        Reservation.checked_out_at.is_(None),
    ).count()

    currently_checked_in = db.query(Reservation).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.checked_in_at.isnot(None),
        Reservation.checked_out_at.is_(None),
    ).count()

    pending_checkin = db.query(Reservation).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.arrival_date <= today,
        Reservation.status == "confirmed",
        Reservation.checked_in_at.is_(None),
    ).count()

    rooms_available = db.query(Room).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
        Room.status == "available",
    ).count()

    rooms_occupied = db.query(Room).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
        Room.status == "occupied",
    ).count()

    rooms_need_attention = db.query(Room).filter(
        Room.hotel_id == hotel_id,
        Room.is_active == True,
        Room.status.in_(("maintenance", "out_of_service")),
    ).count()

    return {
        "arrivals_today": arrivals_today,
        "departures_today": departures_today,
        "currently_checked_in": currently_checked_in,
        "pending_checkin": pending_checkin,
        "rooms_available": rooms_available,
        "rooms_occupied": rooms_occupied,
        "rooms_need_attention": rooms_need_attention,
        "as_of": _now(),
    }


# ---------------------------------------------------------------------------
# Search + detail
# ---------------------------------------------------------------------------

def _project_row(res: Reservation, guest: Guest, room: Room) -> dict:
    return {
        "id": res.id,
        "guest_id": res.guest_id,
        "guest_first_name": guest.first_name if guest else "",
        "guest_last_name": guest.last_name if guest else "",
        "room_id": res.room_id,
        "room_number": room.room_number if room else "",
        "arrival_date": res.arrival_date,
        "departure_date": res.departure_date,
        "status": res.status,
        "currency": res.currency,
        "total_price": res.total_price,
        "nights": (res.departure_date - res.arrival_date).days,
        "checked_in_at": res.checked_in_at,
        "checked_out_at": res.checked_out_at,
    }


def search_reservations(
    db: Session,
    current_user: User,
    query: Optional[str] = None,
    reservation_id: Optional[int] = None,
    status: Optional[str] = None,
    arrival_date: Optional[date] = None,
    limit: int = DEFAULT_SEARCH_LIMIT,
) -> list[dict]:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    hotel_id = current_user.hotel_id
    limit = max(1, min(limit, MAX_SEARCH_RESULTS))

    q = (
        db.query(Reservation, Guest, Room)
        .join(Guest, Guest.id == Reservation.guest_id)
        .join(Room, Room.id == Reservation.room_id)
        .filter(Reservation.hotel_id == hotel_id)
    )

    if reservation_id is not None:
        q = q.filter(Reservation.id == reservation_id)
    if status:
        q = q.filter(Reservation.status == status)
    if arrival_date is not None:
        q = q.filter(Reservation.arrival_date == arrival_date)
    if query and query.strip():
        needle = f"%{query.strip()}%"
        q = q.filter(
            (Guest.first_name.ilike(needle))
            | (Guest.last_name.ilike(needle))
            | (Room.room_number.ilike(needle))
        )

    rows = (
        q.order_by(Reservation.arrival_date.desc(), Reservation.id.desc())
        .limit(limit)
        .all()
    )
    return [_project_row(r, g, room) for r, g, room in rows]


def get_reservation_detail(
    db: Session,
    current_user: User,
    reservation_id: int,
) -> dict:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    row = (
        db.query(Reservation, Guest, Room)
        .join(Guest, Guest.id == Reservation.guest_id)
        .join(Room, Room.id == Reservation.room_id)
        .filter(
            Reservation.id == reservation_id,
            Reservation.hotel_id == current_user.hotel_id,
        )
        .first()
    )
    if row is None:
        raise ReceptionError("not_found", "Reservation not found")
    res, guest, room = row
    return _project_row(res, guest, room)


# ---------------------------------------------------------------------------
# Available rooms
# ---------------------------------------------------------------------------

def list_available_rooms(
    db: Session,
    current_user: User,
    limit: int = 50,
) -> list[dict]:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    limit = max(1, min(limit, 100))
    active_task_room_ids = [
        row[0] for row in db.query(HousekeepingTask.room_id).filter(
            HousekeepingTask.hotel_id == current_user.hotel_id,
            HousekeepingTask.status.in_(("pending", "in_progress")),
        ).all()
    ]
    q = db.query(Room).filter(
        Room.hotel_id == current_user.hotel_id,
        Room.is_active == True,
        Room.status == "available",
    )
    if active_task_room_ids:
        q = q.filter(~Room.id.in_(active_task_room_ids))
    rooms = q.order_by(Room.room_number.asc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "room_number": r.room_number,
            "room_type": r.room_type,
            "capacity": r.capacity,
            "floor": r.floor,
            "base_price": float(r.base_price),
            "currency": r.currency,
            "status": r.status,
        }
        for r in rooms
    ]


# ---------------------------------------------------------------------------
# Check-in
# ---------------------------------------------------------------------------

def check_in(
    db: Session,
    current_user: User,
    reservation_id: int,
) -> dict:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    hotel_id = current_user.hotel_id

    res = db.query(Reservation).filter(
        Reservation.id == reservation_id,
        Reservation.hotel_id == hotel_id,
    ).first()
    if res is None:
        raise ReceptionError("not_found", "Reservation not found")

    if res.status != "confirmed":
        raise ReceptionError("invalid_status",
                             f"Reservation status is '{res.status}', check-in requires 'confirmed'")
    if res.checked_in_at is not None:
        raise ReceptionError("already_checked_in", "Reservation is already checked in")
    if res.checked_out_at is not None:
        raise ReceptionError("already_checked_out", "Reservation has already been checked out")

    room = db.query(Room).filter(
        Room.id == res.room_id,
        Room.hotel_id == hotel_id,
        Room.is_active == True,
    ).first()
    if room is None:
        raise ReceptionError("room_not_found", "Assigned room not found or inactive")

    # Phase 8.2: block check-in if room has active housekeeping task
    active_hk = db.query(HousekeepingTask).filter(
        HousekeepingTask.room_id == res.room_id,
        HousekeepingTask.hotel_id == hotel_id,
        HousekeepingTask.status.in_(("pending", "in_progress")),
    ).first()
    if active_hk is not None:
        raise ReceptionError("room_needs_cleaning",
                             "Room requires housekeeping completion before check-in")

    now = _now()

    # Atomic: reservation checked_in_at
    rows = db.query(Reservation).filter(
        Reservation.id == reservation_id,
        Reservation.hotel_id == hotel_id,
        Reservation.status == "confirmed",
        Reservation.checked_in_at.is_(None),
        Reservation.checked_out_at.is_(None),
    ).update({
        "checked_in_at": now,
        "checked_in_by_user_id": current_user.id,
    }, synchronize_session=False)
    if rows == 0:
        db.rollback()
        raise ReceptionError("concurrent_update",
                             "Reservation state changed concurrently")

    # Atomic: room → occupied (only if currently available/reserved)
    room_rows = db.query(Room).filter(
        Room.id == res.room_id,
        Room.hotel_id == hotel_id,
        Room.status.in_(("available", "reserved")),
    ).update({"status": "occupied"}, synchronize_session=False)
    if room_rows == 0:
        db.rollback()
        raise ReceptionError("room_unavailable",
                             f"Room {room.room_number} is not available for check-in")

    record_event(
        db,
        event_type="reception.checked_in",
        actor_user=current_user,
        hotel_id=hotel_id,
        resource_type="reservation",
        resource_ref=str(reservation_id),
        metadata={
            "room_number": room.room_number,
            "new_status": "occupied",
        },
    )
    db.commit()

    return {
        "reservation_id": reservation_id,
        "status": "checked_in",
        "room_number": room.room_number,
        "checked_in_at": now,
        "message": f"Checked in to room {room.room_number}",
    }


# ---------------------------------------------------------------------------
# Check-out
# ---------------------------------------------------------------------------

def check_out(
    db: Session,
    current_user: User,
    reservation_id: int,
) -> dict:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    hotel_id = current_user.hotel_id

    res = db.query(Reservation).filter(
        Reservation.id == reservation_id,
        Reservation.hotel_id == hotel_id,
    ).first()
    if res is None:
        raise ReceptionError("not_found", "Reservation not found")

    if res.checked_in_at is None:
        raise ReceptionError("not_checked_in", "Reservation has not been checked in")
    if res.checked_out_at is not None:
        raise ReceptionError("already_checked_out", "Reservation is already checked out")

    room = db.query(Room).filter(
        Room.id == res.room_id,
        Room.hotel_id == hotel_id,
    ).first()
    if room is None:
        raise ReceptionError("room_not_found", "Assigned room not found")

    now = _now()

    rows = db.query(Reservation).filter(
        Reservation.id == reservation_id,
        Reservation.hotel_id == hotel_id,
        Reservation.checked_in_at.isnot(None),
        Reservation.checked_out_at.is_(None),
    ).update({
        "checked_out_at": now,
        "status": "completed",
    }, synchronize_session=False)
    if rows == 0:
        db.rollback()
        raise ReceptionError("concurrent_update",
                             "Reservation state changed concurrently")

    # Room → available only if currently occupied
    db.query(Room).filter(
        Room.id == res.room_id,
        Room.hotel_id == hotel_id,
        Room.status == "occupied",
    ).update({"status": "available"}, synchronize_session=False)

    # Phase 8.2: auto-create post-checkout cleaning task
    cleaning_task = HousekeepingTask(
        hotel_id=hotel_id,
        room_id=res.room_id,
        status="pending",
        priority="normal",
        notes="Post check-out cleaning",
    )
    db.add(cleaning_task)
    db.flush()
    record_event(
        db,
        event_type="housekeeping.task_created",
        actor_user=current_user,
        hotel_id=hotel_id,
        resource_type="housekeeping_task",
        resource_ref=str(cleaning_task.id),
        outcome="pending",
        metadata={"room_number": room.room_number, "source": "checkout"},
    )

    record_event(
        db,
        event_type="reception.checked_out",
        actor_user=current_user,
        hotel_id=hotel_id,
        resource_type="reservation",
        resource_ref=str(reservation_id),
        metadata={
            "room_number": room.room_number,
            "previous_status": "occupied",
            "new_status": "available",
        },
    )
    # Phase 9.3: notify housekeeping of post-checkout cleaning
    queue_role_notification(
        db, hotel_id, "housekeeping",
        f"Room {room.room_number} ready for cleaning",
        "Post check-out cleaning required",
        "housekeeping", "normal",
    )
    db.commit()

    return {
        "reservation_id": reservation_id,
        "status": "checked_out",
        "room_number": room.room_number,
        "checked_out_at": now,
        "message": f"Checked out from room {room.room_number}",
    }


# ---------------------------------------------------------------------------
# Room assignment
# ---------------------------------------------------------------------------

def _overlapping_reservation(
    db: Session,
    room_id: int,
    arrival: date,
    departure: date,
    exclude_reservation_id: int,
) -> Optional[Reservation]:
    return db.query(Reservation).filter(
        Reservation.room_id == room_id,
        Reservation.status.in_(("pending", "confirmed")),
        Reservation.arrival_date < departure,
        Reservation.departure_date > arrival,
        Reservation.id != exclude_reservation_id,
    ).first()


def assign_room(
    db: Session,
    current_user: User,
    reservation_id: int,
    new_room_id: int,
) -> dict:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    hotel_id = current_user.hotel_id

    res = db.query(Reservation).filter(
        Reservation.id == reservation_id,
        Reservation.hotel_id == hotel_id,
    ).first()
    if res is None:
        raise ReceptionError("not_found", "Reservation not found")

    if res.checked_in_at is not None:
        raise ReceptionError("already_checked_in",
                             "Cannot reassign room after check-in")
    if res.status not in ("pending", "confirmed"):
        raise ReceptionError("invalid_status",
                             f"Cannot reassign room for reservation in '{res.status}' status")

    new_room = db.query(Room).filter(
        Room.id == new_room_id,
        Room.hotel_id == hotel_id,
        Room.is_active == True,
    ).first()
    if new_room is None:
        raise ReceptionError("room_not_found", "Target room not found")
    if new_room.status != "available":
        raise ReceptionError("room_unavailable",
                             f"Room {new_room.room_number} is not available (status: {new_room.status})")

    if _overlapping_reservation(
        db, new_room_id, res.arrival_date, res.departure_date, res.id,
    ) is not None:
        raise ReceptionError("room_conflict",
                             "Target room has a conflicting active reservation for these dates")

    old_room_id = res.room_id
    res.room_id = new_room_id
    res.updated_at = _now()

    record_event(
        db,
        event_type="reception.room_assigned",
        actor_user=current_user,
        hotel_id=hotel_id,
        resource_type="reservation",
        resource_ref=str(reservation_id),
        metadata={
            "room_number": new_room.room_number,
            "new_status": "assigned",
        },
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise ReceptionError("save_failed", "Failed to save room assignment") from None

    return {
        "reservation_id": reservation_id,
        "room_id": new_room_id,
        "room_number": new_room.room_number,
        "message": f"Assigned to room {new_room.room_number} (was room_id {old_room_id})",
    }


# ---------------------------------------------------------------------------
# History (Phase 7.5 audit integration)
# ---------------------------------------------------------------------------

def get_history(
    db: Session,
    current_user: User,
    limit: int = 50,
) -> dict:
    if current_user.hotel_id is None:
        raise ReceptionError("hotel_required",
                             "Reception operations require a hotel-scoped user")
    from backend.app.database.models.audit_log import AuditLog

    limit = max(1, min(limit, 100))
    q = db.query(AuditLog).filter(
        AuditLog.hotel_id == current_user.hotel_id,
        AuditLog.event_type.like("reception.%"),
    )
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
                "confirmation_id": r.confirmation_id,
                "outcome": r.outcome,
                "created_at": r.created_at,
            }
            for r in rows
        ],
        "count": total,
    }
