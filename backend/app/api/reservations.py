"""Reservation API endpoints"""
from typing import List, Optional
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.guest import Guest
from backend.app.database.models.room import Room
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.user import User
from backend.app.database.schemas.reservation import (
    ReservationCreate,
    ReservationUpdate,
    ReservationResponse,
    ALLOWED_TRANSITIONS,
    TERMINAL_STATUSES,
    ACTIVE_STATUSES,
)
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["reservations"])


def _visible(query, current_user: User, hotel_attr):
    """Apply hotel scoping to a query."""
    if current_user.hotel_id is not None:
        return query.filter(hotel_attr == current_user.hotel_id)
    return query


def _serialize(r: Reservation) -> ReservationResponse:
    return ReservationResponse.model_validate(r)


def _check_overlap(
    db: Session,
    room_id: int,
    arrival: date,
    departure: date,
    exclude_id: Optional[int] = None,
):
    """Return the first active overlapping reservation for this room, if any."""
    q = db.query(Reservation).filter(
        Reservation.room_id == room_id,
        Reservation.status.in_(ACTIVE_STATUSES),
        Reservation.arrival_date < departure,
        Reservation.departure_date > arrival,
    )
    if exclude_id is not None:
        q = q.filter(Reservation.id != exclude_id)
    return q.first()


@router.post("", response_model=ReservationResponse, status_code=status.HTTP_201_CREATED)
async def create_reservation(
    reservation_data: ReservationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.create")),
):
    """Create a new reservation (always starts in 'pending' status)."""
    # 1. Hotel visible & active
    hotel_query = db.query(Hotel).filter(
        Hotel.id == reservation_data.hotel_id, Hotel.is_active == True
    )
    hotel_query = _visible(hotel_query, current_user, Hotel.id)
    if not hotel_query.first():
        raise HTTPException(status_code=404, detail="Hotel not found")

    # 2. Guest belongs to that hotel and is active
    guest = db.query(Guest).filter(
        Guest.id == reservation_data.guest_id, Guest.is_active == True
    ).first()
    if not guest or guest.hotel_id != reservation_data.hotel_id:
        raise HTTPException(status_code=404, detail="Guest not found")

    # 3. Room belongs to that hotel and is active
    room = db.query(Room).filter(
        Room.id == reservation_data.room_id, Room.is_active == True
    ).first()
    if not room or room.hotel_id != reservation_data.hotel_id:
        raise HTTPException(status_code=404, detail="Room not found")

    # 4. No overlapping active reservation on the same room
    if _check_overlap(
        db,
        reservation_data.room_id,
        reservation_data.arrival_date,
        reservation_data.departure_date,
    ):
        raise HTTPException(
            status_code=409,
            detail="Room already has an active reservation overlapping these dates",
        )

    db_reservation = Reservation(
        hotel_id=reservation_data.hotel_id,
        guest_id=reservation_data.guest_id,
        room_id=reservation_data.room_id,
        arrival_date=reservation_data.arrival_date,
        departure_date=reservation_data.departure_date,
        total_price=reservation_data.total_price,
        currency=reservation_data.currency or "USD",
        status="pending",
    )

    try:
        db.add(db_reservation)
        db.commit()
        db.refresh(db_reservation)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create reservation")

    return _serialize(db_reservation)


@router.get("", response_model=List[ReservationResponse])
async def list_reservations(
    hotel_id: Optional[int] = Query(None),
    guest_id: Optional[int] = Query(None),
    room_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.view")),
):
    """List reservations. Scoped users see only their hotel."""
    q = db.query(Reservation)
    q = _visible(q, current_user, Reservation.hotel_id)
    if current_user.hotel_id is None and hotel_id is not None:
        q = q.filter(Reservation.hotel_id == hotel_id)
    if guest_id is not None:
        q = q.filter(Reservation.guest_id == guest_id)
    if room_id is not None:
        q = q.filter(Reservation.room_id == room_id)
    if status_filter is not None:
        q = q.filter(Reservation.status == status_filter)
    return [_serialize(r) for r in q.all()]


@router.get("/{reservation_id}", response_model=ReservationResponse)
async def get_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.view")),
):
    q = db.query(Reservation).filter(Reservation.id == reservation_id)
    q = _visible(q, current_user, Reservation.hotel_id)
    reservation = q.first()
    if not reservation:
        raise HTTPException(status_code=404, detail="Reservation not found")
    return _serialize(reservation)


@router.put("/{reservation_id}", response_model=ReservationResponse)
async def update_reservation(
    reservation_id: int,
    reservation_data: ReservationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.update")),
):
    """Update a reservation. Terminal statuses are not modifiable."""
    q = db.query(Reservation).filter(Reservation.id == reservation_id)
    q = _visible(q, current_user, Reservation.hotel_id)
    reservation = q.first()
    if not reservation:
        raise HTTPException(status_code=404, detail="Reservation not found")

    if reservation.status in TERMINAL_STATUSES:
        raise HTTPException(status_code=404, detail="Reservation not found")

    update_data = reservation_data.model_dump(exclude_unset=True)

    # Status transition handling
    if "status" in update_data:
        new_status = update_data["status"]
        if new_status == reservation.status:
            del update_data["status"]
        elif new_status == "cancelled":
            raise HTTPException(
                status_code=400,
                detail="Use DELETE to cancel a reservation",
            )
        else:
            allowed = ALLOWED_TRANSITIONS.get(reservation.status, set())
            if new_status not in allowed:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Cannot transition from '{reservation.status}' "
                        f"to '{new_status}'"
                    ),
                )

    # Date change: validate range and re-check overlap
    new_arrival = update_data.get("arrival_date", reservation.arrival_date)
    new_departure = update_data.get("departure_date", reservation.departure_date)
    if new_arrival >= new_departure:
        raise HTTPException(
            status_code=422,
            detail="departure_date must be strictly after arrival_date",
        )
    if "arrival_date" in update_data or "departure_date" in update_data:
        if _check_overlap(
            db, reservation.room_id, new_arrival, new_departure,
            exclude_id=reservation.id,
        ):
            raise HTTPException(
                status_code=409,
                detail="Room already has an active reservation overlapping these dates",
            )

    for field, value in update_data.items():
        setattr(reservation, field, value)

    try:
        db.commit()
        db.refresh(reservation)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to update reservation")

    return _serialize(reservation)


@router.delete("/{reservation_id}", status_code=status.HTTP_200_OK)
async def cancel_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.cancel")),
):
    """Cancel a reservation (sets status to 'cancelled')."""
    q = db.query(Reservation).filter(Reservation.id == reservation_id)
    q = _visible(q, current_user, Reservation.hotel_id)
    reservation = q.first()
    if not reservation:
        raise HTTPException(status_code=404, detail="Reservation not found")

    if reservation.status in TERMINAL_STATUSES:
        raise HTTPException(status_code=404, detail="Reservation not found")

    reservation.status = "cancelled"
    try:
        db.commit()
        db.refresh(reservation)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to cancel reservation")

    return {"detail": "Reservation cancelled successfully"}