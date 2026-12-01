"""Notification API endpoints (Phase 3 base + Phase 9.3 extensions)."""
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.database import get_db
from backend.app.database.models.notification import Notification
from backend.app.database.models.user import User
from backend.app.database.models.hotel import Hotel
from backend.app.database.schemas.notification import (
    NotificationCreate,
    NotificationBroadcast,
    NotificationResponse,
    UnreadCountResponse,
)
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["notifications"])


def _visible_to_user(query, current_user: User):
    """Scope to hotel + (own recipient_user_id OR own role)."""
    return query.filter(
        Notification.hotel_id == current_user.hotel_id,
        or_(
            Notification.recipient_user_id == current_user.id,
            Notification.role == current_user.role,
        ),
    )


@router.post("", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
async def create_notification(
    payload: NotificationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.create")),
):
    """Phase 3 contract: create a user-targeted notification."""
    hq = db.query(Hotel).filter(Hotel.id == payload.hotel_id)
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    if not hq.first():
        raise HTTPException(status_code=404, detail="Hotel not found")

    recipient = db.query(User).filter(User.id == payload.recipient_user_id).first()
    if not recipient or recipient.hotel_id != payload.hotel_id:
        raise HTTPException(status_code=404, detail="Recipient not found")

    notif = Notification(
        hotel_id=payload.hotel_id,
        recipient_user_id=payload.recipient_user_id,
        role=None,
        title=payload.title,
        body=payload.body,
        category=payload.category or "general",
        priority=payload.priority or "normal",
        link=payload.link,
        is_read=False,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


@router.post("/broadcast", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
async def broadcast_notification(
    payload: NotificationBroadcast,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.create")),
):
    """Phase 9.3: role-targeted notification (all users with a given role see it)."""
    hq = db.query(Hotel).filter(Hotel.id == payload.hotel_id)
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    if not hq.first():
        raise HTTPException(status_code=404, detail="Hotel not found")

    notif = Notification(
        hotel_id=payload.hotel_id,
        recipient_user_id=None,
        role=payload.role,
        title=payload.title,
        body=payload.body,
        category=payload.category or "general",
        priority=payload.priority or "normal",
        link=payload.link,
        is_read=False,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


@router.get("", response_model=List[NotificationResponse])
async def list_notifications(
    is_read: Optional[bool] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.view")),
):
    q = _visible_to_user(db.query(Notification), current_user)
    if is_read is not None:
        q = q.filter(Notification.is_read == is_read)
    return q.order_by(Notification.created_at.desc()).limit(limit).all()


@router.get("/unread-count", response_model=UnreadCountResponse)
async def get_unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.view")),
):
    count = _visible_to_user(db.query(Notification), current_user).filter(
        Notification.is_read == False
    ).count()
    return {"count": count}


@router.put("/read-all")
async def mark_all_as_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.update")),
):
    _visible_to_user(db.query(Notification), current_user).filter(
        Notification.is_read == False
    ).update({"is_read": True, "read_at": datetime.utcnow(), "updated_at": datetime.utcnow()})
    db.commit()
    return {"status": "ok"}


@router.get("/{notification_id}", response_model=NotificationResponse)
async def get_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.view")),
):
    notif = _visible_to_user(db.query(Notification), current_user).filter(
        Notification.id == notification_id
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    return notif


@router.put("/{notification_id}/read", response_model=NotificationResponse)
async def mark_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("notification.update")),
):
    notif = _visible_to_user(db.query(Notification), current_user).filter(
        Notification.id == notification_id
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.utcnow()
        notif.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(notif)
    return notif
