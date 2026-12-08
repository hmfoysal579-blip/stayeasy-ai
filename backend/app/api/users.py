"""User management API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.database.models import User
from backend.app.database.models.hotel import Hotel
from backend.app.schemas.user import UserResponse, UserCreate, UserUpdate, UserListResponse
from backend.app.security import (
    get_current_user,
    hash_password,
    Permission,
    is_valid_role,
    ALL_ROLES,
)
from backend.app.security.permission_dependencies import require_permission


# Create router
router = APIRouter(prefix="/users", tags=["User Management"])


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_active_admin_count(db: Session) -> int:
    """
    Count the number of active admin users in the system.
    
    Args:
        db: Database session
        
    Returns:
        Number of active admin users
    """
    return db.query(func.count(User.id)).filter(
        User.role == "admin",
        User.is_active == True
    ).scalar()


def _validate_hotel_scope(db: Session, hotel_id) -> None:
    """
    Validate that a non-null hotel_id references an existing, active hotel.
    
    Args:
        db: Database session
        hotel_id: The proposed hotel scope. None is always allowed (global).
        
    Raises:
        404: If a non-null hotel_id does not exist or is inactive.
    """
    if hotel_id is None:
        return
    hotel = db.query(Hotel).filter(
        Hotel.id == hotel_id,
        Hotel.is_active == True,
    ).first()
    if not hotel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel not found"
        )


def user_to_response(user: User) -> UserResponse:
    """
    Convert a User database model to a safe response schema.
    
    Args:
        user: User database model
        
    Returns:
        UserResponse with safe public information only
    """
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        hotel_id=user.hotel_id,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at
    )


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.get(
    "",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all users",
    description="Retrieve a list of all users in the system. Requires user.view permission."
)
async def list_users(
    current_user: User = Depends(require_permission(Permission.USER_VIEW)),
    db: Session = Depends(get_db)
) -> UserListResponse:
    """
    List all users in the system.
    
    This is a protected endpoint that requires the `user.view` permission.
    
    Args:
        current_user: Authenticated user with user.view permission
        db: Database session
        
    Returns:
        List of all users with metadata
        
    Raises:
        401: If user is not authenticated
        403: If user lacks user.view permission
    """
    
    # Fetch users (scoped callers only see their hotel)
    query = db.query(User)
    if current_user.hotel_id is not None:
        query = query.filter(User.hotel_id == current_user.hotel_id)
    users = query.all()
    
    # Convert to response schema
    user_responses = [user_to_response(user) for user in users]
    
    return UserListResponse(
        users=user_responses,
        count=len(user_responses)
    )


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a single user",
    description="Retrieve information about a specific user. Requires user.view permission."
)
async def get_user(
    user_id: int,
    current_user: User = Depends(require_permission(Permission.USER_VIEW)),
    db: Session = Depends(get_db)
) -> UserResponse:
    """
    Get a specific user by ID.
    
    This is a protected endpoint that requires the `user.view` permission.
    
    Args:
        user_id: The ID of the user to retrieve
        current_user: Authenticated user with user.view permission
        db: Database session
        
    Returns:
        Safe user information
        
    Raises:
        401: If user is not authenticated
        403: If user lacks user.view permission
        404: If the user does not exist
    """
    
    # Query for the user (scoped callers only see their hotel)
    query = db.query(User).filter(User.id == user_id)
    if current_user.hotel_id is not None:
        query = query.filter(User.hotel_id == current_user.hotel_id)
    user = query.first()
    
    # Check if user exists
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Return safe response
    return user_to_response(user)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user",
    description="Create a new user account. Requires user.create permission."
)
async def create_user(
    user_data: UserCreate,
    current_user: User = Depends(require_permission(Permission.USER_CREATE)),
    db: Session = Depends(get_db)
) -> UserResponse:
    """
    Create a new user account.
    
    This is a protected endpoint that requires the `user.create` permission.
    
    Validates:
    - Username uniqueness
    - Email uniqueness
    - Role validity
    - Password requirements
    - Hotel scope (if provided, must be an existing active hotel)
    
    Args:
        user_data: User creation request data
        current_user: Authenticated user with user.create permission
        db: Database session
        
    Returns:
        The newly created user (safe response)
        
    Raises:
        400: If validation fails (invalid role, password too weak)
        401: If user is not authenticated
        403: If user lacks user.create permission
        404: If a supplied hotel_id does not exist or is inactive
        409: If username or email already exists
    """
    
    # Validate role
    if user_data.role not in ALL_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Must be one of: {', '.join(ALL_ROLES)}"
        )
    
    # SECURITY: only admin may be globally scoped (hotel_id=None).
    # A non-admin with hotel_id=None would see every hotel's data.
    if user_data.hotel_id is None and user_data.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Non-admin users must be assigned to a hotel (hotel_id cannot be null)",
        )
    
    # Check username uniqueness
    existing_username = db.query(User).filter(
        User.username == user_data.username
    ).first()
    
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists"
        )
    
    # Check email uniqueness
    existing_email = db.query(User).filter(
        User.email == user_data.email
    ).first()
    
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already exists"
        )
    
    # Validate hotel scope
    _validate_hotel_scope(db, user_data.hotel_id)
    
    # Create new user with hashed password
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        full_name=user_data.full_name,
        role=user_data.role,
        hotel_id=user_data.hotel_id,
        is_active=True
    )
    
    # Add to database
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    # Return safe response
    return user_to_response(new_user)


@router.put(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a user",
    description="Update user information. Requires user.update permission."
)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    current_user: User = Depends(require_permission(Permission.USER_UPDATE)),
    db: Session = Depends(get_db)
) -> UserResponse:
    """
    Update an existing user's information.
    
    This is a protected endpoint that requires the `user.update` permission.
    
    Can update:
    - email
    - full_name
    - role
    - hotel_id (explicit null clears scope; omitted preserves current value)
    - is_active (activate/deactivate)
    
    Cannot update:
    - username (immutable)
    - password (separate flow)
    - hashed_password (never from client)
    
    Protects against:
    - Deactivating the last active admin
    - Changing email to a duplicate
    - Changing role to an invalid value
    - Setting hotel_id to a nonexistent or inactive hotel
    
    Args:
        user_id: The ID of the user to update
        user_data: User update request data
        current_user: Authenticated user with user.update permission
        db: Database session
        
    Returns:
        The updated user (safe response)
        
    Raises:
        400: If validation fails
        401: If user is not authenticated
        403: If user lacks user.update permission or trying to deactivate last admin
        404: If the user does not exist, or the supplied hotel_id is invalid
        409: If email already exists
    """
    
    # Fetch the user to update (scoped callers only see their hotel)
    query = db.query(User).filter(User.id == user_id)
    if current_user.hotel_id is not None:
        query = query.filter(User.hotel_id == current_user.hotel_id)
    user = query.first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # ========================================================================
    # PROTECTION: Last Active Admin Cannot Be Deactivated
    # ========================================================================
    if user_data.is_active is False and not user.is_active is False:
        # We're trying to deactivate this user
        if user.role == "admin" and user.is_active:
            # This is an active admin. Check if it's the last one.
            active_admin_count = get_active_admin_count(db)
            
            if active_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot deactivate the last active administrator. At least one admin must remain active."
                )
    
    # ========================================================================
    # VALIDATION
    # ========================================================================
    
    # Validate role if provided
    if user_data.role is not None and user_data.role not in ALL_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Must be one of: {', '.join(ALL_ROLES)}"
        )
    
    # Check email uniqueness if provided
    if user_data.email is not None and user_data.email != user.email:
        existing_email = db.query(User).filter(
            User.email == user_data.email
        ).first()
        
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already exists"
            )
    
    # Validate hotel scope if the client explicitly set it to a non-null value
    if "hotel_id" in user_data.model_fields_set and user_data.hotel_id is not None:
        _validate_hotel_scope(db, user_data.hotel_id)
    
    # SECURITY: only admin may remain/have null hotel_id (global scope)
    if "hotel_id" in user_data.model_fields_set and user_data.hotel_id is None:
        resulting_role = user_data.role if user_data.role is not None else user.role
        if resulting_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only admin role may have a null hotel_id (global scope)",
            )
    
    # ========================================================================
    # UPDATE FIELDS
    # ========================================================================
    
    if user_data.email is not None:
        user.email = user_data.email
    
    if user_data.full_name is not None:
        user.full_name = user_data.full_name
    
    if user_data.role is not None:
        user.role = user_data.role
    
    if "hotel_id" in user_data.model_fields_set:
        # Explicitly provided (either a value or null). Set it.
        user.hotel_id = user_data.hotel_id
    
    if user_data.is_active is not None:
        user.is_active = user_data.is_active
    
    # Save to database
    db.commit()
    db.refresh(user)
    
    # Return safe response
    return user_to_response(user)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
    description="Deactivate (soft-delete) a user account. Requires user.delete permission."
)
async def deactivate_user(
    user_id: int,
    current_user: User = Depends(require_permission(Permission.USER_DELETE)),
    db: Session = Depends(get_db)
) -> None:
    """
    Deactivate (soft-delete) a user account.
    
    This is a protected endpoint that requires the `user.delete` permission.
    
    Soft deletion preserves database integrity and historical records.
    Deactivated users cannot log in.
    
    Protects against:
    - Deactivating the last active admin
    
    Args:
        user_id: The ID of the user to deactivate
        current_user: Authenticated user with user.delete permission
        db: Database session
        
    Returns:
        None (204 No Content)
        
    Raises:
        401: If user is not authenticated
        403: If user lacks user.delete permission or trying to deactivate last admin
        404: If the user does not exist
    """
    
    # Fetch the user to deactivate (scoped callers only see their hotel)
    query = db.query(User).filter(User.id == user_id)
    if current_user.hotel_id is not None:
        query = query.filter(User.hotel_id == current_user.hotel_id)
    user = query.first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # ========================================================================
    # PROTECTION: Last Active Admin Cannot Be Deactivated
    # ========================================================================
    if user.role == "admin" and user.is_active:
        # This is an active admin. Check if it's the last one.
        active_admin_count = get_active_admin_count(db)
        
        if active_admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot deactivate the last active administrator. At least one admin must remain active."
            )
    
    # Soft delete: set is_active to False
    user.is_active = False
    db.commit()