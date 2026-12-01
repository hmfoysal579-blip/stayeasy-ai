"""Room Service API endpoints"""
from typing import List, Optional
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.guest import Guest
from backend.app.database.models.menu_item import MenuItem
from backend.app.database.models.room_service_order import RoomServiceOrder
from backend.app.database.models.room_service_order_item import RoomServiceOrderItem
from backend.app.database.models.user import User
from backend.app.database.schemas.room_service_order import (
    OrderCreate,
    OrderStatusUpdate,
    OrderResponse,
    OrderItemResponse,
    ALLOWED_TRANSITIONS,
)
from backend.app.security.permission_dependencies import require_permission


router = APIRouter(tags=["room-service"])


def _visible(query, current_user: User):
    if current_user.hotel_id is not None:
        return query.filter(RoomServiceOrder.hotel_id == current_user.hotel_id)
    return query


def _serialize_order(db: Session, order: RoomServiceOrder) -> OrderResponse:
    guest = db.query(Guest).filter(Guest.id == order.guest_id).first()
    room = db.query(Room).filter(Room.id == order.room_id).first()

    item_rows = db.query(RoomServiceOrderItem).filter(
        RoomServiceOrderItem.order_id == order.id
    ).all()

    items_out = []
    for it in item_rows:
        mi = db.query(MenuItem).filter(MenuItem.id == it.menu_item_id).first()
        items_out.append(
            OrderItemResponse(
                id=it.id,
                menu_item_id=it.menu_item_id,
                menu_item_name=mi.name if mi else None,
                quantity=it.quantity,
                unit_price=it.unit_price,
            )
        )

    guest_full_name = (
        f"{guest.first_name} {guest.last_name}" if guest else None
    )

    return OrderResponse(
        id=order.id,
        hotel_id=order.hotel_id,
        guest_id=order.guest_id,
        guest_full_name=guest_full_name,
        room_id=order.room_id,
        room_number=room.room_number if room else None,
        status=order.status,
        total_amount=order.total_amount,
        currency=order.currency,
        notes=order.notes,
        items=items_out,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


@router.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    order_data: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room_service.create")),
):
    """Create a room service order. Reception uses this."""
    hq = db.query(Hotel).filter(
        Hotel.id == order_data.hotel_id, Hotel.is_active == True
    )
    if current_user.hotel_id is not None:
        hq = hq.filter(Hotel.id == current_user.hotel_id)
    if not hq.first():
        raise HTTPException(status_code=404, detail="Hotel not found")

    guest = db.query(Guest).filter(
        Guest.id == order_data.guest_id, Guest.is_active == True
    ).first()
    if not guest or guest.hotel_id != order_data.hotel_id:
        raise HTTPException(status_code=404, detail="Guest not found")

    room = db.query(Room).filter(
        Room.id == order_data.room_id, Room.is_active == True
    ).first()
    if not room or room.hotel_id != order_data.hotel_id:
        raise HTTPException(status_code=404, detail="Room not found")

    menu_items_map = {}
    currencies_seen = set()
    for line in order_data.items:
        if line.menu_item_id in menu_items_map:
            raise HTTPException(
                status_code=400,
                detail=f"Duplicate menu_item_id {line.menu_item_id} in items",
            )
        mi = db.query(MenuItem).filter(
            MenuItem.id == line.menu_item_id, MenuItem.is_available == True
        ).first()
        if not mi or mi.hotel_id != order_data.hotel_id:
            raise HTTPException(
                status_code=404,
                detail=f"Menu item {line.menu_item_id} not found or unavailable",
            )
        menu_items_map[line.menu_item_id] = mi
        currencies_seen.add(mi.currency or "USD")

    if len(currencies_seen) > 1:
        raise HTTPException(
            status_code=400,
            detail="All menu items in an order must share the same currency",
        )
    order_currency = next(iter(currencies_seen)) if currencies_seen else "USD"

    total = Decimal("0")
    for line in order_data.items:
        mi = menu_items_map[line.menu_item_id]
        total += Decimal(str(mi.price)) * line.quantity

    db_order = RoomServiceOrder(
        hotel_id=order_data.hotel_id,
        guest_id=order_data.guest_id,
        room_id=order_data.room_id,
        status="pending",
        total_amount=total,
        currency=order_currency,
        notes=order_data.notes,
    )

    try:
        db.add(db_order)
        db.flush()
        for line in order_data.items:
            mi = menu_items_map[line.menu_item_id]
            db.add(
                RoomServiceOrderItem(
                    order_id=db_order.id,
                    menu_item_id=line.menu_item_id,
                    quantity=line.quantity,
                    unit_price=mi.price,
                )
            )
        db.commit()
        db.refresh(db_order)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create order (integrity)")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to create order")

    return _serialize_order(db, db_order)


@router.get("/orders", response_model=List[OrderResponse])
async def list_orders(
    hotel_id: Optional[int] = Query(None),
    guest_id: Optional[int] = Query(None),
    room_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room_service.view")),
):
    q = db.query(RoomServiceOrder)
    q = _visible(q, current_user)
    if current_user.hotel_id is None and hotel_id is not None:
        q = q.filter(RoomServiceOrder.hotel_id == hotel_id)
    if guest_id is not None:
        q = q.filter(RoomServiceOrder.guest_id == guest_id)
    if room_id is not None:
        q = q.filter(RoomServiceOrder.room_id == room_id)
    if status_filter is not None:
        q = q.filter(RoomServiceOrder.status == status_filter)
    return [_serialize_order(db, o) for o in q.all()]


@router.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room_service.view")),
):
    q = db.query(RoomServiceOrder).filter(RoomServiceOrder.id == order_id)
    q = _visible(q, current_user)
    order = q.first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return _serialize_order(db, order)


@router.put("/orders/{order_id}/status", response_model=OrderResponse)
async def update_status(
    order_id: int,
    status_update: OrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("room_service.update")),
):
    """Update order status. Restaurant fulfills; reception cannot."""
    q = db.query(RoomServiceOrder).filter(RoomServiceOrder.id == order_id)
    q = _visible(q, current_user)
    order = q.first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    new_status = status_update.status
    current_status = order.status

    if new_status == current_status:
        return _serialize_order(db, order)

    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition from '{current_status}' to '{new_status}'",
        )

    order.status = new_status
    try:
        db.commit()
        db.refresh(order)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=400, detail="Failed to update order status")

    return _serialize_order(db, order)