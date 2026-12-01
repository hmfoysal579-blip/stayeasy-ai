"""Notification Pydantic schemas (Phase 3 base + Phase 9.3 additions)."""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator


VALID_CATEGORIES = {
    "general", "system", "reservation", "reception",
    "housekeeping", "maintenance", "restaurant",
    "guest_experience", "management",
}
VALID_PRIORITIES = {"low", "normal", "high", "urgent"}
VALID_ROLES = {
    "admin", "manager", "reception", "housekeeping",
    "maintenance", "restaurant", "guest",
}


class NotificationCreate(BaseModel):
    """Phase 3 contract: targeted at a specific user."""
    hotel_id: int = Field(..., gt=0)
    recipient_user_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=1, max_length=200)
    body: str = Field(..., min_length=1, max_length=2000)
    category: Optional[str] = "general"
    priority: Optional[str] = "normal"
    link: Optional[str] = Field(None, max_length=255)

    @field_validator("category")
    @classmethod
    def _valid_category(cls, v):
        if v is not None and v not in VALID_CATEGORIES:
            raise ValueError(f"category must be one of: {sorted(VALID_CATEGORIES)}")
        return v

    @field_validator("priority")
    @classmethod
    def _valid_priority(cls, v):
        if v is not None and v not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of: {sorted(VALID_PRIORITIES)}")
        return v


class NotificationBroadcast(BaseModel):
    """Phase 9.3: role-targeted notification."""
    hotel_id: int = Field(..., gt=0)
    role: str
    title: str = Field(..., min_length=1, max_length=200)
    body: str = Field(..., min_length=1, max_length=2000)
    category: Optional[str] = "general"
    priority: Optional[str] = "normal"
    link: Optional[str] = Field(None, max_length=255)

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v):
        if v not in VALID_ROLES:
            raise ValueError(f"role must be one of: {sorted(VALID_ROLES)}")
        return v

    @field_validator("category")
    @classmethod
    def _valid_category(cls, v):
        if v is not None and v not in VALID_CATEGORIES:
            raise ValueError(f"category must be one of: {sorted(VALID_CATEGORIES)}")
        return v

    @field_validator("priority")
    @classmethod
    def _valid_priority(cls, v):
        if v is not None and v not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of: {sorted(VALID_PRIORITIES)}")
        return v


class NotificationResponse(BaseModel):
    id: int
    hotel_id: int
    recipient_user_id: Optional[int] = None
    role: Optional[str] = None
    category: str
    priority: str = "normal"
    title: str
    body: str
    link: Optional[str] = None
    is_read: bool
    created_at: datetime
    updated_at: datetime
    read_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UnreadCountResponse(BaseModel):
    count: int
