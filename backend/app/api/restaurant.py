"""Restaurant (menu items) API endpoints"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.menu_item import MenuItem
from backend.app.database.models.user import User
from backend.app.database.schemas.menu_item import (
    MenuItemCreate,
    MenuItemUpdate,
    MenuItemResponse,
)
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["restaurant"])


def _visible(query, current_user: User):
    if current_user.hotel_id is not None:
        return query.filter(MenuItem.hotel_id == current_user.hotel_id)
    return query


@router.post("/menu-items", response_model=MenuItemResponse, status_code=status.HTTP_201_CREATED)
async def create_menu_item(
    item_data: MenuItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("restaurant.create")),
):
    """Create a new menu item."""
    hq = db.query(Hotel).filter(
        Hotel.id == item_data.hotel_id, Hotel.is_active == True
    )
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    if not hq.first():
        raise HTTPException(status_code=404, detail="Hotel not found")

    existing = db.query(MenuItem).filter(
        MenuItem.hotel_id == item_data.hotel_id,
        MenuItem.name == item_data.name.strip(),
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Menu item '{item_data.name}' already exists in this hotel",
        )

    db_item = MenuItem(
        hotel_id=item_data.hotel_id,
        name=item_data.name.strip(),
        description=item_data.description,
        category=item_data.category or "main",
        price=item_data.price,
        currency=item_data.currency or "USD",
        is_available=item_data.is_available if item_data.is_available is not None else True,
    )

    try:
        db.add(db_item)
        db.commit()
        db.refresh(db_item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Menu item already exists in this hotel",
        )
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create menu item")

    return db_item


@router.get("/menu-items", response_model=List[MenuItemResponse])
async def list_menu_items(
    hotel_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    is_available: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("restaurant.view")),
):
    """List menu items. Scoped users see only their hotel."""
    q = db.query(MenuItem)
    q = _visible(q, current_user)
    if current_user.hotel_id is None and hotel_id is not None:
        q = q.filter(MenuItem.hotel_id == hotel_id)
    if category is not None:
        q = q.filter(MenuItem.category == category)
    if is_available is not None:
        q = q.filter(MenuItem.is_available == is_available)
    return q.all()


@router.get("/menu-items/{item_id}", response_model=MenuItemResponse)
async def get_menu_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("restaurant.view")),
):
    q = db.query(MenuItem).filter(MenuItem.id == item_id)
    q = _visible(q, current_user)
    item = q.first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return item


@router.put("/menu-items/{item_id}", response_model=MenuItemResponse)
async def update_menu_item(
    item_id: int,
    item_data: MenuItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("restaurant.update")),
):
    """Update a menu item. hotel_id is immutable."""
    q = db.query(MenuItem).filter(MenuItem.id == item_id)
    q = _visible(q, current_user)
    item = q.first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    update_data = item_data.model_dump(exclude_unset=True)
    update_data.pop("id", None)
    update_data.pop("hotel_id", None)

    if "name" in update_data and update_data["name"]:
        update_data["name"] = update_data["name"].strip()
        existing = db.query(MenuItem).filter(
            MenuItem.hotel_id == item.hotel_id,
            MenuItem.name == update_data["name"],
            MenuItem.id != item_id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Menu item '{update_data['name']}' already exists in this hotel",
            )

    for field, value in update_data.items():
        setattr(item, field, value)

    try:
        db.commit()
        db.refresh(item)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Menu item name conflict",
        )
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to update menu item")

    return item