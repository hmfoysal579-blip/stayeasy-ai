"""Authentication API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from backend.app.database import SessionLocal, get_db
from backend.app.database.models import User
from backend.app.security import (
    verify_password,
    create_access_token,
    get_current_user,
    require_admin,
    Permission,
    has_permission,
)
from backend.app.security.permission_dependencies import require_permission
from backend.app.middleware.rate_limit import login_limiter

# Define request/response schemas
class LoginRequest(BaseModel):
    """Login request schema."""
    username: str
    password: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "username": "testuser",
                "password": "TestPassword123!"
            }
        }


class UserResponse(BaseModel):
    """Safe user information response (never includes password fields)."""
    id: int
    username: str
    email: str
    full_name: str | None
    role: str
    hotel_id: int | None = None
    is_active: bool
    
    class Config:
        from_attributes = True


class LoginResponse(BaseModel):
    """Login response schema with access token."""
    access_token: str
    token_type: str
    user: UserResponse
    
    class Config:
        json_schema_extra = {
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "user": {
                    "id": 1,
                    "username": "testuser",
                    "email": "test@example.com",
                    "full_name": "Test User",
                    "role": "guest",
                    "is_active": True
                }
            }
        }


class RoleTestResponse(BaseModel):
    """Response for role test endpoint."""
    message: str
    user_id: int
    username: str
    role: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "message": "Admin role verified",
                "user_id": 1,
                "username": "admin_user",
                "role": "admin"
            }
        }


class PermissionTestResponse(BaseModel):
    """Response for permission test endpoint."""
    message: str
    user_id: int
    username: str
    role: str
    permission: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "message": "Permission verified",
                "user_id": 1,
                "username": "admin_user",
                "role": "admin",
                "permission": "guest.create"
            }
        }


# Create router
router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def login(
    credentials: LoginRequest,
    db: Session = Depends(get_db)
) -> LoginResponse:
    """
    Login endpoint with JWT token generation.
    
    Takes username and password, verifies credentials, and returns access token with user info.
    
    Returns:
        200 OK: If credentials are valid and user is active
        401 Unauthorized: If username/password is invalid
        403 Forbidden: If user account is inactive
    """
    
    # Phase 10.4: rate-limit login attempts per username (5 per 15 min)
    _allowed, _retry = login_limiter.is_allowed(
        f"login:{credentials.username}", max_requests=5, window_seconds=900
    )
    if not _allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many login attempts. Try again in {_retry} seconds.",
            headers={"Retry-After": str(_retry)},
        )

    # Find user by username
    user = db.query(User).filter(User.username == credentials.username).first()
    
    # Check if user exists and password is correct
    # Return generic error for both "user not found" and "password incorrect"
    # to prevent username enumeration attacks
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password"
        )
    
    # Check if user account is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    # Create access token
    access_token = create_access_token(
        data={"sub": str(user.id)}
    )
    
    # Return successful login response with token
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            hotel_id=user.hotel_id,
            is_active=user.is_active
        )
    )


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
) -> UserResponse:
    """
    Get current authenticated user's information.
    
    This is a protected endpoint that requires a valid access token.
    
    Usage:
        Authorization: Bearer <access_token>
    
    Returns:
        200 OK: Safe user information
        401 Unauthorized: If token is missing, invalid, or expired
    """
    
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        hotel_id=current_user.hotel_id,
        is_active=current_user.is_active
    )


@router.get("/role-test/admin", response_model=RoleTestResponse, status_code=status.HTTP_200_OK)
async def test_admin_role(
    current_user: User = Depends(require_admin)
) -> RoleTestResponse:
    """
    Test endpoint that requires admin role.
    
    This endpoint is protected by both:
    1. Authentication (requires valid access token)
    2. Authorization (requires admin role)
    
    Usage:
        Authorization: Bearer <access_token>
    
    Returns:
        200 OK: If user is authenticated and has admin role
        401 Unauthorized: If token is missing, invalid, or expired
        403 Forbidden: If user is authenticated but does not have admin role
    """
    
    return RoleTestResponse(
        message="Admin role verified",
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role
    )


@router.get("/permission-test/guest-create", response_model=PermissionTestResponse, status_code=status.HTTP_200_OK)
async def test_guest_create_permission(
    current_user: User = Depends(require_permission(Permission.GUEST_CREATE))
) -> PermissionTestResponse:
    """
    Test endpoint that requires guest.create permission.
    
    This endpoint is protected by:
    1. Authentication (requires valid access token)
    2. Authorization (requires guest.create permission)
    
    Roles with this permission: admin, manager, reception
    Roles without this permission: housekeeping, maintenance, restaurant, guest
    
    Usage:
        Authorization: Bearer <access_token>
    
    Returns:
        200 OK: If user is authenticated and has guest.create permission
        401 Unauthorized: If token is missing, invalid, or expired
        403 Forbidden: If user is authenticated but lacks guest.create permission
    """
    
    return PermissionTestResponse(
        message="Permission verified",
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        permission=Permission.GUEST_CREATE.value
    )