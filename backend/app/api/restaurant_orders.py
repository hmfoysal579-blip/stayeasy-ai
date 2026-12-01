"""Phase 8.4 — Restaurant & Room Service Orders API."""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.restaurant import Order, OrderItem
from backend.app.database.models.menu_item import MenuItem
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.database.schemas.restaurant import (
    OrderCreate, OrderResponse, OrderStatusUpdate
)
from backend.app.security.dependencies import get_current_user
from backend.app.security.permission_dependencies import require_permission
from backend.app.db_helpers.notify import queue_role_notification

router = APIRouter(tags=["restaurant-orders"])

# Valid transition map
VALID_TRANSITIONS = {
    "new": {"confirmed", "cancelled"},
    "confirmed": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"delivered", "cancelled"},
    "delivered": set(),
    "cancelled": set()
}

@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new room service order (Guest or Staff)."""
    # Verify room
    room = db.query(Room).filter(Room.id == payload.room_id, Room.hotel_id == current_user.hotel_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found in your hotel")

    order = Order(
        hotel_id=current_user.hotel_id,
        room_id=payload.room_id,
        status="new",
        notes=payload.notes,
        total_amount=0
    )
    db.add(order)
    db.flush() # get order.id

    total = 0
    for item_req in payload.items:
        menu_item = db.query(MenuItem).filter(
            MenuItem.id == item_req.menu_item_id, 
            MenuItem.hotel_id == current_user.hotel_id,
            MenuItem.is_available == True
        ).first()
        
        if not menu_item:
            db.rollback()
            raise HTTPException(status_code=400, detail=f"Menu item {item_req.menu_item_id} not available or invalid")

        line_total = menu_item.price * item_req.quantity
        total += line_total

        order_item = OrderItem(
            order_id=order.id,
            menu_item_id=menu_item.id,
            quantity=item_req.quantity,
            price_at_order=menu_item.price,
            item_name=menu_item.name
        )
        db.add(order_item)

    order.total_amount = total
    # Phase 9.3: notify restaurant staff of new order
    queue_role_notification(
        db, current_user.hotel_id, "restaurant",
        f"New order #{order.id}",
        f"Room {order.room_id} placed an order. Total: ${order.total_amount}",
        "restaurant",
        "normal",
    )
    db.commit()
    db.refresh(order)
    return order

@router.get("", response_model=List[OrderResponse])
async def list_orders(
    status_filter: str = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("restaurant.view")),
):
    """List orders for the kitchen/restaurant staff."""
    q = db.query(Order).filter(Order.hotel_id == current_user.hotel_id)
    if status_filter:
        q = q.filter(Order.status == status_filter)
    
    return q.order_by(Order.created_at.desc()).all()

@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """View a specific order (Guest or Staff)."""
    order = db.query(Order).filter(Order.id == order_id, Order.hotel_id == current_user.hotel_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@router.put("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("restaurant.update")),
):
    """Update order status (Kitchen/Restaurant Staff only)."""
    order = db.query(Order).filter(Order.id == order_id, Order.hotel_id == current_user.hotel_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if payload.status not in VALID_TRANSITIONS.get(order.status, set()):
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid status transition from '{order.status}' to '{payload.status}'"
        )

    order.status = payload.status
    db.commit()
    db.refresh(order)
    return order
