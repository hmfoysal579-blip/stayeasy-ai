"""Phase 8.5 — Guest Request API endpoints."""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.guest_request import GuestRequest
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.database.schemas.guest_request import (
    GuestRequestCreate,
    GuestRequestReply,
    GuestRequestResponse,
)
from backend.app.security.dependencies import get_current_user
from backend.app.security.permission_dependencies import require_permission
from backend.app.db_helpers.notify import queue_role_notification

router = APIRouter(tags=["guest-requests"])

@router.post("", response_model=GuestRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_request(
    payload: GuestRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new guest request (ticket)."""
    # Verify room exists and belongs to the user's hotel
    room = db.query(Room).filter(Room.id == payload.room_id, Room.hotel_id == current_user.hotel_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found in your hotel")

    req = GuestRequest(
        hotel_id=current_user.hotel_id,
        room_id=payload.room_id,
        department=payload.department.lower(),
        message=payload.message,
        status="pending"
    )
    db.add(req)
    # Phase 9.3: notify target department (silent if role doesn't match a known department)
    queue_role_notification(
        db, current_user.hotel_id, (payload.department or "").lower(),
        f"New request from Room {room.room_number}",
        payload.message or "",
        payload.department or "general",
        "normal",
    )
    db.commit()
    db.refresh(req)
    return req

@router.get("", response_model=List[GuestRequestResponse])
async def list_requests(
    department: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List guest requests. Order takers only see their department."""
    q = db.query(GuestRequest).filter(GuestRequest.hotel_id == current_user.hotel_id)

    # Role-based isolation for Order Takers
    if current_user.role in ["housekeeping", "maintenance", "room_service"]:
        # Force the department filter to match their role
        q = q.filter(GuestRequest.department == current_user.role)
    elif department:
        # Admins/Managers can filter by any department
        q = q.filter(GuestRequest.department == department.lower())

    if status_filter:
        q = q.filter(GuestRequest.status == status_filter)

    return q.order_by(GuestRequest.created_at.desc()).all()

@router.put("/{request_id}/reply", response_model=GuestRequestResponse)
async def reply_to_request(
    request_id: int,
    payload: GuestRequestReply,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("housekeeping.view")), # Or maintenance.view
):
    """Order Taker replies to a guest request and updates status."""
    q = db.query(GuestRequest).filter(
        GuestRequest.id == request_id,
        GuestRequest.hotel_id == current_user.hotel_id
    )
    
    # Enforce that order takers can only reply to their own department
    if current_user.role in ["housekeeping", "maintenance", "room_service"]:
        q = q.filter(GuestRequest.department == current_user.role)
        
    req = q.first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found or unauthorized")

    req.reply_message = payload.reply_message
    req.status = payload.status
    db.commit()
    db.refresh(req)
    return req
