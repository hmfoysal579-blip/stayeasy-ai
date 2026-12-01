"""User request and response schemas for API operations."""

from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime


class UserResponse(BaseModel):
    """
    Safe user response schema. 
    
    This schema is used for all user information returned to clients.
    It NEVER includes password hashes or sensitive internal data.
    """
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    role: str
    hotel_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "username": "john_reception",
                "email": "john@example.com",
                "full_name": "John Smith",
                "role": "reception",
                "is_active": True,
                "created_at": "2026-10-01T10:00:00",
                "updated_at": "2026-10-01T10:00:00"
            }
        }


class UserCreate(BaseModel):
    """
    User creation request schema.
    
    This schema validates incoming user creation requests.
    The plain password is received here but NEVER stored in plaintext.
    """
    username: str = Field(
        ..., 
        min_length=3, 
        max_length=50,
        description="Unique username (3-50 characters)"
    )
    email: EmailStr = Field(
        ...,
        description="Valid email address"
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Password (8-128 characters, must be complex)"
    )
    full_name: Optional[str] = Field(
        None,
        max_length=100,
        description="User's full name"
    )
    role: str = Field(
        "guest",
        description="User role (admin, manager, reception, housekeeping, maintenance, restaurant, guest)"
    )
    hotel_id: Optional[int] = Field(
        None,
        description="Optional hotel scope. NULL means global access."
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "username": "john_reception",
                "email": "john@example.com",
                "password": "SecurePass123!",
                "full_name": "John Smith",
                "role": "reception"
            }
        }


class UserUpdate(BaseModel):
    """
    User update request schema.
    
    This schema validates updates to existing users.
    Password changes are NOT handled here (would require separate secure flow).
    """
    email: Optional[EmailStr] = Field(
        None,
        description="Updated email address"
    )
    full_name: Optional[str] = Field(
        None,
        max_length=100,
        description="Updated full name"
    )
    role: Optional[str] = Field(
        None,
        description="Updated role"
    )
    hotel_id: Optional[int] = Field(
        None,
        description="Updated hotel scope. Explicit null clears scope; omitted preserves current scope."
    )
    is_active: Optional[bool] = Field(
        None,
        description="Activate or deactivate user"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "john.updated@example.com",
                "full_name": "John Smith Updated",
                "role": "manager",
                "is_active": True
            }
        }


class UserListResponse(BaseModel):
    """
    User list response schema.
    """
    users: list[UserResponse]
    count: int
    
    class Config:
        json_schema_extra = {
            "example": {
                "users": [
                    {
                        "id": 1,
                        "username": "admin",
                        "email": "admin@example.com",
                        "full_name": "Admin User",
                        "role": "admin",
                        "is_active": True,
                        "created_at": "2026-10-01T10:00:00",
                        "updated_at": "2026-10-01T10:00:00"
                    }
                ],
                "count": 1
            }
        }
