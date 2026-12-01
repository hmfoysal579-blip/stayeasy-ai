"""Room API endpoints"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.database.schemas.room import RoomCreate, RoomUpdate, RoomResponse
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["rooms"])


@router.post("", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
async def create_room(
    room_data: RoomCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room.create")),
):
    hotel_query = db.query(Hotel).filter(Hotel.id == room_data.hotel_id)
    if current_user.hotel_id is not None:
        hotel_query = hotel_query.filter(Hotel.id == current_user.hotel_id)
    hotel = hotel_query.first()
    if not hotel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    existing = db.query(Room).filter(
        Room.hotel_id == room_data.hotel_id,
        Room.room_number == room_data.room_number,
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Room number '{room_data.room_number}' already exists in this hotel",
        )

    db_room = Room(
        hotel_id=room_data.hotel_id,
        room_number=room_data.room_number.strip(),
        room_type=room_data.room_type.strip(),
        capacity=room_data.capacity,
        floor=room_data.floor,
        base_price=room_data.base_price,
        description=room_data.description,
        currency=room_data.currency or "USD",
        status=room_data.status or "available",
    )

    try:
        db.add(db_room)
        db.commit()
        db.refresh(db_room)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Room number already exists in this hotel",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create room",
        )

    return db_room


@router.get("", response_model=List[RoomResponse])
async def list_rooms(
    hotel_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room.view")),
):
    query = db.query(Room).filter(Room.is_active == True)
    if current_user.hotel_id is not None:
        # Scoped user: server-enforced filter; supplied hotel_id is ignored.
        query = query.filter(Room.hotel_id == current_user.hotel_id)
    elif hotel_id is not None:
        query = query.filter(Room.hotel_id == hotel_id)
    return query.all()


@router.get("/{room_id}", response_model=RoomResponse)
async def get_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room.view")),
):
    query = db.query(Room).filter(Room.id == room_id, Room.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Room.hotel_id == current_user.hotel_id)
    room = query.first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found")
    return room


@router.put("/{room_id}", response_model=RoomResponse)
async def update_room(
    room_id: int,
    room_data: RoomUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room.update")),
):
    # Soft-deleted rooms are not reachable, even for update.
    query = db.query(Room).filter(Room.id == room_id, Room.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Room.hotel_id == current_user.hotel_id)
    room = query.first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found")

    update_data = room_data.dict(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("hotel_id", None)

    if "room_number" in update_data and update_data["room_number"]:
        update_data["room_number"] = update_data["room_number"].strip()
        existing = db.query(Room).filter(
            Room.hotel_id == room.hotel_id,
            Room.room_number == update_data["room_number"],
            Room.id != room_id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Room number '{update_data['room_number']}' already exists in this hotel",
            )

    if "room_type" in update_data and update_data["room_type"]:
        update_data["room_type"] = update_data["room_type"].strip()

    for field, value in update_data.items():
        setattr(room, field, value)

    try:
        db.commit()
        db.refresh(room)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Room number already exists in this hotel",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update room",
        )

    return room


@router.delete("/{room_id}", status_code=status.HTTP_200_OK)
async def delete_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room.delete")),
):
    # Only active rooms can be soft-deleted; already-deleted rooms are 404.
    query = db.query(Room).filter(Room.id == room_id, Room.is_active == True)
    if current_user.hotel_id is not None:
        query = query.filter(Room.hotel_id == current_user.hotel_id)
    room = query.first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found")

    room.is_active = False
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to delete room",
        )

    return {"detail": "Room deactivated successfully"}