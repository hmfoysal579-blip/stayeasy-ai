"""Room Service Order Pydantic schemas"""
from typing import Optional, List
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field, field_validator


ALLOWED_ORDER_STATUSES = {"pending", "preparing", "delivered", "cancelled"}
TERMINAL_STATUSES = {"delivered", "cancelled"}
ALLOWED_TRANSITIONS = {
    "pending": {"preparing", "cancelled"},
    "preparing": {"delivered", "cancelled"},
    "delivered": set(),
    "cancelled": set(),
}


class OrderItemCreate(BaseModel):
    menu_item_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=1000)


class OrderCreate(BaseModel):
    hotel_id: int = Field(..., gt=0)
    guest_id: int = Field(..., gt=0)
    room_id: int = Field(..., gt=0)
    items: List[OrderItemCreate] = Field(..., min_length=1, max_length=100)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("items")
    @classmethod
    def _items_not_empty(cls, v):
        if not v:
            raise ValueError("items must contain at least one line")
        return v


class OrderStatusUpdate(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def _valid_status(cls, v):
        if v not in ALLOWED_ORDER_STATUSES:
            raise ValueError(
                f"status must be one of: {sorted(ALLOWED_ORDER_STATUSES)}"
            )
        return v


class OrderItemResponse(BaseModel):
    id: int
    menu_item_id: int
    menu_item_name: Optional[str] = None
    quantity: int
    unit_price: Decimal

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    id: int
    hotel_id: int
    guest_id: int
    guest_full_name: Optional[str] = None
    room_id: int
    room_number: Optional[str] = None
    status: str
    total_amount: Decimal
    currency: Optional[str] = None
    notes: Optional[str] = None
    items: List[OrderItemResponse] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True