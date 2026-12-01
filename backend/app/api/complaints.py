"""Complaint API endpoints"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.guest import Guest
from backend.app.database.models.room import Room
from backend.app.database.models.complaint import Complaint
from backend.app.database.models.user import User
from backend.app.database.schemas.complaint import (
    ComplaintCreate,
    ComplaintUpdate,
    ComplaintResponse,
)
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["complaints"])


def _visible(query, current_user: User):
    if current_user.hotel_id is not None:
        return query.filter(Complaint.hotel_id == current_user.hotel_id)
    return query


@router.post("", response_model=ComplaintResponse, status_code=status.HTTP_201_CREATED)
async def create_complaint(
    complaint_data: ComplaintCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("complaint.create")),
):
    """Create a new complaint."""
    # 1. Hotel exists, active, visible
    hq = db.query(Hotel).filter(
        Hotel.id == complaint_data.hotel_id, Hotel.is_active == True
    )
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    if not hq.first():
        raise HTTPException(status_code=404, detail="Hotel not found")

    # 2. Guest exists, active, belongs to hotel
    guest = db.query(Guest).filter(
        Guest.id == complaint_data.guest_id, Guest.is_active == True
    ).first()
    if not guest or guest.hotel_id != complaint_data.hotel_id:
        raise HTTPException(status_code=404, detail="Guest not found")

    # 3. Room (if provided): exists, active, belongs to hotel
    if complaint_data.room_id is not None:
        room = db.query(Room).filter(
            Room.id == complaint_data.room_id, Room.is_active == True
        ).first()
        if not room or room.hotel_id != complaint_data.hotel_id:
            raise HTTPException(status_code=404, detail="Room not found")

    db_complaint = Complaint(
        hotel_id=complaint_data.hotel_id,
        guest_id=complaint_data.guest_id,
        room_id=complaint_data.room_id,
        subject=complaint_data.subject.strip(),
        description=complaint_data.description.strip(),
        status=complaint_data.status or "open",
        priority=complaint_data.priority or "normal",
    )

    try:
        db.add(db_complaint)
        db.commit()
        db.refresh(db_complaint)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create complaint")

    return db_complaint


@router.get("", response_model=List[ComplaintResponse])
async def list_complaints(
    hotel_id: Optional[int] = Query(None),
    guest_id: Optional[int] = Query(None),
    room_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("complaint.view")),
):
    q = db.query(Complaint)
    q = _visible(q, current_user)
    if current_user.hotel_id is None and hotel_id is not None:
        q = q.filter(Complaint.hotel_id == hotel_id)
    if guest_id is not None:
        q = q.filter(Complaint.guest_id == guest_id)
    if room_id is not None:
        q = q.filter(Complaint.room_id == room_id)
    if status_filter is not None:
        q = q.filter(Complaint.status == status_filter)
    return q.all()


@router.get("/{complaint_id}", response_model=ComplaintResponse)
async def get_complaint(
    complaint_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("complaint.view")),
):
    q = db.query(Complaint).filter(Complaint.id == complaint_id)
    q = _visible(q, current_user)
    complaint = q.first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return complaint


@router.put("/{complaint_id}", response_model=ComplaintResponse)
async def update_complaint(
    complaint_id: int,
    complaint_data: ComplaintUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("complaint.update")),
):
    """Update a complaint (status, priority, text, resolution notes)."""
    q = db.query(Complaint).filter(Complaint.id == complaint_id)
    q = _visible(q, current_user)
    complaint = q.first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")

    update_data = complaint_data.model_dump(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("hotel_id", None)
    update_data.pop("guest_id", None)
    update_data.pop("room_id", None)

    if "subject" in update_data and update_data["subject"]:
        update_data["subject"] = update_data["subject"].strip()
    if "description" in update_data and update_data["description"]:
        update_data["description"] = update_data["description"].strip()

    for field, value in update_data.items():
        setattr(complaint, field, value)

    try:
        db.commit()
        db.refresh(complaint)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to update complaint")

    return complaint