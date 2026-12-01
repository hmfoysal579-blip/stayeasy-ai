"""Phase 8.1 — Reception API endpoints."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.user import User
from backend.app.database.schemas.reception import (
    ReceptionDashboardResponse,
    ReceptionReservationView,
    ReceptionHistoryResponse,
    CheckinRequest,
    CheckoutRequest,
    RoomAssignRequest,
    CheckinResponse,
    CheckoutResponse,
    RoomAssignResponse,
)
from backend.app.reception.exceptions import ReceptionError
from backend.app.reception.service import (
    get_dashboard,
    search_reservations,
    get_reservation_detail,
    list_available_rooms,
    check_in,
    check_out,
    assign_room,
    get_history,
)
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["reception"])


def _handle_err(exc: ReceptionError) -> HTTPException:
    status_map = {
        "not_found": 404,
        "room_not_found": 404,
        "hotel_required": 403,
        "invalid_status": 409,
        "not_checked_in": 409,
        "already_checked_in": 409,
        "already_checked_out": 409,
        "room_unavailable": 409,
        "room_conflict": 409,
        "concurrent_update": 409,
        "save_failed": 500,
    }
    return HTTPException(
        status_code=status_map.get(exc.code, 400),
        detail=exc.message,
    )


@router.get("/dashboard", response_model=ReceptionDashboardResponse)
async def reception_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.view")),
):
    try:
        data = get_dashboard(db, current_user)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return ReceptionDashboardResponse(**data)


@router.get("/reservations", response_model=list[ReceptionReservationView])
async def reception_search_reservations(
    q: Optional[str] = Query(default=None, description="Search by guest name or room number"),
    reservation_id: Optional[int] = Query(default=None, gt=0),
    status: Optional[str] = Query(default=None),
    arrival_date: Optional[date] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.view")),
):
    try:
        rows = search_reservations(
            db, current_user,
            query=q, reservation_id=reservation_id,
            status=status, arrival_date=arrival_date, limit=limit,
        )
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return [ReceptionReservationView(**r) for r in rows]


@router.get("/reservations/{reservation_id}", response_model=ReceptionReservationView)
async def reception_reservation_detail(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.view")),
):
    try:
        row = get_reservation_detail(db, current_user, reservation_id)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return ReceptionReservationView(**row)


@router.get("/rooms/available")
async def reception_available_rooms(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room.view")),
):
    try:
        rows = list_available_rooms(db, current_user, limit=limit)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return {"items": rows, "count": len(rows)}


@router.post("/check-in", response_model=CheckinResponse)
async def reception_check_in(
    payload: CheckinRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.update")),
):
    try:
        data = check_in(db, current_user, payload.reservation_id)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return CheckinResponse(**data)


@router.post("/check-out", response_model=CheckoutResponse)
async def reception_check_out(
    payload: CheckoutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.update")),
):
    try:
        data = check_out(db, current_user, payload.reservation_id)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return CheckoutResponse(**data)


@router.post("/assign-room", response_model=RoomAssignResponse)
async def reception_assign_room(
    payload: RoomAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.update")),
):
    try:
        data = assign_room(db, current_user, payload.reservation_id, payload.room_id)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return RoomAssignResponse(**data)


@router.get("/history", response_model=ReceptionHistoryResponse)
async def reception_history(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("reservation.view")),
):
    try:
        data = get_history(db, current_user, limit=limit)
    except ReceptionError as exc:
        raise _handle_err(exc) from None
    return ReceptionHistoryResponse(**data)
