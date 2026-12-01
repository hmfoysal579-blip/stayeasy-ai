"""Guest API endpoints"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.guest import Guest
from backend.app.database.models.user import User
from backend.app.database.schemas.guest import GuestCreate, GuestUpdate, GuestResponse
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["guests"])


@router.post("", response_model=GuestResponse, status_code=status.HTTP_201_CREATED)
async def create_guest(
    guest_data: GuestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.create")),
):
    """Create a new guest. Hotel must exist and be visible to the caller."""
    hotel_query = db.query(Hotel).filter(
        Hotel.id == guest_data.hotel_id, Hotel.is_active == True
    )
    if current_user.hotel_id is not None:
        hotel_query = hotel_query.filter(Hotel.id == current_user.hotel_id)
    hotel = hotel_query.first()
    if not hotel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found"
        )

    if guest_data.email is not None:
        existing = db.query(Guest).filter(
            Guest.hotel_id == guest_data.hotel_id,
            Guest.email == str(guest_data.email),
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Guest email '{guest_data.email}' already exists in this hotel",
            )

    db_guest = Guest(
        hotel_id=guest_data.hotel_id,
        first_name=guest_data.first_name.strip(),
        last_name=guest_data.last_name.strip(),
        email=str(guest_data.email) if guest_data.email else None,
        phone=guest_data.phone,
        address_line1=guest_data.address_line1,
        address_line2=guest_data.address_line2,
        city=guest_data.city,
        country=guest_data.country,
        postal_code=guest_data.postal_code,
    )

    try:
        db.add(db_guest)
        db.commit()
        db.refresh(db_guest)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Guest email already exists in this hotel",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create guest",
        )

    return db_guest


@router.get("", response_model=List[GuestResponse])
async def list_guests(
    hotel_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.view")),
):
    """List active guests. Scoped users see only their hotel."""
    query = db.query(Guest).filter(Guest.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Guest.hotel_id == current_user.hotel_id)
    elif hotel_id is not None:
        query = query.filter(Guest.hotel_id == hotel_id)
    return query.all()


@router.get("/{guest_id}", response_model=GuestResponse)
async def get_guest(
    guest_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.view")),
):
    """Get a specific guest."""
    query = db.query(Guest).filter(Guest.id == guest_id, Guest.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Guest.hotel_id == current_user.hotel_id)
    guest = query.first()
    if not guest:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found"
        )
    return guest


@router.put("/{guest_id}", response_model=GuestResponse)
async def update_guest(
    guest_id: int,
    guest_data: GuestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.update")),
):
    """Update a guest. hotel_id cannot be changed."""
    query = db.query(Guest).filter(Guest.id == guest_id, Guest.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Guest.hotel_id == current_user.hotel_id)
    guest = query.first()
    if not guest:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found"
        )

    update_data = guest_data.dict(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("hotel_id", None)

    if "first_name" in update_data and update_data["first_name"]:
        update_data["first_name"] = update_data["first_name"].strip()
    if "last_name" in update_data and update_data["last_name"]:
        update_data["last_name"] = update_data["last_name"].strip()

    if "email" in update_data and update_data["email"] is not None:
        new_email = str(update_data["email"])
        existing = db.query(Guest).filter(
            Guest.hotel_id == guest.hotel_id,
            Guest.email == new_email,
            Guest.id != guest_id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Guest email '{new_email}' already exists in this hotel",
            )
        update_data["email"] = new_email

    for field, value in update_data.items():
        setattr(guest, field, value)

    try:
        db.commit()
        db.refresh(guest)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Guest email already exists in this hotel",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update guest",
        )

    return guest


@router.delete("/{guest_id}", status_code=status.HTTP_200_OK)
async def delete_guest(
    guest_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("guest.delete")),
):
    """Soft-delete a guest. Only active guests; scoped users limited to their hotel."""
    query = db.query(Guest).filter(Guest.id == guest_id, Guest.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Guest.hotel_id == current_user.hotel_id)
    guest = query.first()
    if not guest:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Guest not found"
        )

    guest.is_active = False
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to delete guest",
        )

    return {"detail": "Guest deactivated successfully"}