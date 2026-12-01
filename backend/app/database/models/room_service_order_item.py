"""Room Service Order Item database model."""
from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Numeric
from backend.app.database.base import Base


class RoomServiceOrderItem(Base):
    """One line item inside a room service order.

    Table: room_service_order_items

    unit_price is a snapshot of the menu item's price at order time.
    Later changes to the menu item's price do not affect this row.
    """

    __tablename__ = "room_service_order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(
        Integer, ForeignKey("room_service_orders.id"), nullable=False, index=True
    )
    menu_item_id = Column(
        Integer, ForeignKey("menu_items.id"), nullable=False, index=True
    )
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)