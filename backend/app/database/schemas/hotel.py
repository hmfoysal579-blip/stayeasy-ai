"""Hotel Pydantic schemas"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, EmailStr


class HotelBase(BaseModel):
    """Base Hotel schema"""
    name: str = Field(..., min_length=1, max_length=255, description="Hotel name")
    code: str = Field(..., min_length=1, max_length=50, description="Unique hotel code")
    description: Optional[str] = Field(None, max_length=1000)
    address: Optional[str] = Field(None, max_length=255)
    city: Optional[str] = Field(None, max_length=100)
    country: Optional[str] = Field(None, max_length=100)
    postal_code: Optional[str] = Field(None, max_length=20)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[EmailStr] = None
    timezone: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=10)


class HotelCreate(HotelBase):
    """Hotel creation schema"""
    pass


class HotelUpdate(BaseModel):
    """Hotel update schema"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    address: Optional[str] = Field(None, max_length=255)
    city: Optional[str] = Field(None, max_length=100)
    country: Optional[str] = Field(None, max_length=100)
    postal_code: Optional[str] = Field(None, max_length=20)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[EmailStr] = None
    timezone: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=10)
    is_active: Optional[bool] = None


class HotelResponse(BaseModel):
    """Hotel response schema"""
    id: int
    name: str
    code: str
    description: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    timezone: Optional[str] = None
    currency: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True