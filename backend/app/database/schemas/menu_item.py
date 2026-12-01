"""Menu item Pydantic schemas"""
from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field, field_validator


ALLOWED_MENU_CATEGORIES = {"appetizer", "main", "dessert", "beverage", "other"}


def _validate_category(v):
    if v is None:
        return v
    if v not in ALLOWED_MENU_CATEGORIES:
        raise ValueError(f"category must be one of: {sorted(ALLOWED_MENU_CATEGORIES)}")
    return v


class MenuItemBase(BaseModel):
    """Base Menu Item schema"""
    hotel_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = "main"
    price: Decimal = Field(..., ge=0)
    currency: Optional[str] = Field("USD", max_length=10)
    is_available: Optional[bool] = True

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v):
        if v is None or not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("category")
    @classmethod
    def _category(cls, v):
        return _validate_category(v)


class MenuItemCreate(MenuItemBase):
    """Create schema"""
    pass


class MenuItemUpdate(BaseModel):
    """Update schema. hotel_id is immutable."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = None
    price: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, max_length=10)
    is_available: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v):
        if v is None:
            return v
        if not v.strip():
            raise ValueError("must not be empty")
        return v.strip()

    @field_validator("category")
    @classmethod
    def _category(cls, v):
        return _validate_category(v)


class MenuItemResponse(BaseModel):
    """Response schema"""
    id: int
    hotel_id: int
    name: str
    description: Optional[str] = None
    category: str
    price: Decimal
    currency: Optional[str] = None
    is_available: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True