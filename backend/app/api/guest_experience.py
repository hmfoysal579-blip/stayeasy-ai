"""Phase 8.5 — Guest Experience API (Complaints & Feedback)."""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.database import get_db
from backend.app.database.models.guest_experience import GuestComplaint, GuestFeedback
from backend.app.database.models.guest_request import GuestRequest
from backend.app.database.models.user import User
from backend.app.database.schemas.guest_experience import (
    ComplaintCreate, ComplaintUpdate, ComplaintResponse,
    FeedbackCreate, FeedbackResponse, GuestExperienceStats
)
from backend.app.security.dependencies import get_current_user
from backend.app.db_helpers.notify import queue_role_notification
from backend.app.security.permission_dependencies import require_permission

router = APIRouter(tags=["guest-experience"])

@router.get("/dashboard", response_model=GuestExperienceStats)
async def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("report.view")),
):
    """Get Guest Experience dashboard stats."""
    hotel_id = current_user.hotel_id
    total_requests = db.query(func.count(GuestRequest.id)).filter(GuestRequest.hotel_id == hotel_id).scalar() or 0
    open_complaints = db.query(func.count(GuestComplaint.id)).filter(
        GuestComplaint.hotel_id == hotel_id,
        GuestComplaint.status.in_(("new", "investigating"))
    ).scalar() or 0
    high_priority_complaints = db.query(func.count(GuestComplaint.id)).filter(
        GuestComplaint.hotel_id == hotel_id,
        GuestComplaint.severity == "high",
        GuestComplaint.status != "closed"
    ).scalar() or 0
    avg_rating = db.query(func.avg(GuestFeedback.rating)).filter(GuestFeedback.hotel_id == hotel_id).scalar() or 0.0
    total_feedback = db.query(func.count(GuestFeedback.id)).filter(GuestFeedback.hotel_id == hotel_id).scalar() or 0

    return {
        "total_requests": total_requests,
        "open_complaints": open_complaints,
        "high_priority_complaints": high_priority_complaints,
        "average_rating": round(float(avg_rating), 1),
        "total_feedback": total_feedback
    }

# ================= COMPLAINTS =================

@router.post("/complaints", response_model=ComplaintResponse, status_code=status.HTTP_201_CREATED)
async def create_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.update")),
):
    """Create a new guest complaint."""
    complaint = GuestComplaint(
        hotel_id=current_user.hotel_id,
        **payload.model_dump()
    )
    db.add(complaint)
    # Phase 9.3: notify managers of new complaint
    _sev = (payload.severity or "medium").lower()
    queue_role_notification(
        db, current_user.hotel_id, "manager",
        "URGENT: High-priority complaint" if _sev == "high" else f"New {_sev} complaint",
        payload.description or "",
        "guest_experience",
        "urgent" if _sev == "high" else "normal",
    )
    queue_role_notification(
        db, current_user.hotel_id, "admin",
        f"New {_sev} complaint",
        payload.description or "",
        "guest_experience",
        "high" if _sev == "high" else "normal",
    )
    db.commit()
    db.refresh(complaint)
    return complaint

@router.get("/complaints", response_model=List[ComplaintResponse])
async def list_complaints(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("report.view")),
):
    q = db.query(GuestComplaint).filter(GuestComplaint.hotel_id == current_user.hotel_id)
    if status_filter:
        q = q.filter(GuestComplaint.status == status_filter)
    return q.order_by(GuestComplaint.created_at.desc()).all()

@router.put("/complaints/{complaint_id}", response_model=ComplaintResponse)
async def update_complaint(
    complaint_id: int,
    payload: ComplaintUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.update")),
):
    q = db.query(GuestComplaint).filter(
        GuestComplaint.id == complaint_id,
        GuestComplaint.hotel_id == current_user.hotel_id
    )
    complaint = q.first()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")

    if payload.status == "closed" and not payload.resolution_details:
        raise HTTPException(status_code=400, detail="Resolution details required to close a complaint")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(complaint, field, value)
    
    db.commit()
    db.refresh(complaint)
    return complaint

# ================= FEEDBACK =================

@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def create_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record guest feedback (Guests or Staff)."""
    feedback = GuestFeedback(
        hotel_id=current_user.hotel_id,
        **payload.model_dump()
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback

@router.get("/feedback", response_model=List[FeedbackResponse])
async def list_feedback(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("report.view")),
):
    return db.query(GuestFeedback).filter(GuestFeedback.hotel_id == current_user.hotel_id).order_by(GuestFeedback.created_at.desc()).all()
