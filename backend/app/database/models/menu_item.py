"""Menu item database model."""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Numeric,
    UniqueConstraint,
)
from backend.app.database.base import Base


class MenuItem(Base):
    """A menu item offered by a hotel's restaurant.

    Table: menu_items

    No soft-delete endpoint exists because 'restaurant.delete' permission
    is not defined. Items are made unavailable via is_available (via PUT).

    Per-hotel name uniqueness enforced by uq_menu_item_hotel_name.
    """

    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint("hotel_id", "name", name="uq_menu_item_hotel_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("hotels.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False, index=True)
    description = Column(String(500), nullable=True)
    category = Column(String(50), nullable=False, default="main")
    price = Column(Numeric(10, 2), nullable=False, default=0)
    currency = Column(String(10), nullable=False, default="USD")
    is_available = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )