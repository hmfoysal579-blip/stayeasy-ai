"""Hotel API endpoints"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.database.schemas.hotel import HotelCreate, HotelUpdate, HotelResponse
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["hotels"])


@router.post("", response_model=HotelResponse, status_code=status.HTTP_201_CREATED)
async def create_hotel(
    hotel_data: HotelCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("hotel.create")),
):
    """Create a new hotel"""
    # Scoped users cannot create new hotels.
    if current_user.hotel_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Scoped users cannot create hotels",
        )

    existing_hotel = db.query(Hotel).filter(Hotel.code == hotel_data.code).first()
    if existing_hotel:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hotel code '{hotel_data.code}' already exists",
        )

    db_hotel = Hotel(
        name=hotel_data.name.strip(),
        code=hotel_data.code.strip(),
        description=hotel_data.description,
        address=hotel_data.address,
        city=hotel_data.city,
        country=hotel_data.country,
        postal_code=hotel_data.postal_code,
        phone=hotel_data.phone,
        email=hotel_data.email,
        timezone=hotel_data.timezone or "UTC",
        currency=hotel_data.currency or "USD",
    )

    try:
        db.add(db_hotel)
        db.commit()
        db.refresh(db_hotel)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hotel code already exists",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create hotel",
        )

    return db_hotel


@router.get("", response_model=List[HotelResponse])
async def list_hotels(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("hotel.view")),
):
    """List all active hotels"""
    query = db.query(Hotel).filter(Hotel.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Hotel.id == current_user.hotel_id)
    return query.all()


@router.get("/{hotel_id}", response_model=HotelResponse)
async def get_hotel(
    hotel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("hotel.view")),
):
    """Get a specific hotel"""
    query = db.query(Hotel).filter(Hotel.id == hotel_id, Hotel.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Hotel.id == current_user.hotel_id)
    hotel = query.first()
    if not hotel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    return hotel


@router.put("/{hotel_id}", response_model=HotelResponse)
async def update_hotel(
    hotel_id: int,
    hotel_data: HotelUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("hotel.update")),
):
    """Update a hotel"""
    query = db.query(Hotel).filter(Hotel.id == hotel_id)
    if current_user.hotel_id is not None:
        query = query.filter(Hotel.id == current_user.hotel_id)
    hotel = query.first()
    if not hotel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    update_data = hotel_data.dict(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("created_at", None)

    if "name" in update_data and update_data["name"]:
        update_data["name"] = update_data["name"].strip()

    for field, value in update_data.items():
        setattr(hotel, field, value)

    try:
        db.commit()
        db.refresh(hotel)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hotel code already exists or conflict with another hotel",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update hotel",
        )

    return hotel


@router.delete("/{hotel_id}", status_code=status.HTTP_200_OK)
async def delete_hotel(
    hotel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("hotel.delete")),
):
    """Soft delete: set is_active to False"""
    query = db.query(Hotel).filter(Hotel.id == hotel_id)
    if current_user.hotel_id is not None:
        query = query.filter(Hotel.id == current_user.hotel_id)
    hotel = query.first()
    if not hotel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    hotel.is_active = False
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to delete hotel",
        )

    return {"detail": "Hotel deactivated successfully"}