"""FastAPI authentication dependencies."""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.database.models import User
from backend.app.security.token import verify_token, get_user_id_from_token

# Create security scheme for Swagger UI
security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    """
    FastAPI dependency to get the currently authenticated user.
    
    This dependency:
    1. Extracts the Bearer token from Authorization header
    2. Validates the token signature and expiration
    3. Extracts the user ID from the token
    4. Queries the database for the user
    5. Verifies the user is active
    6. Returns the authenticated User object
    
    Can be used in route handlers like:
        @app.get("/protected")
        async def protected_route(current_user: User = Depends(get_current_user)):
            return {"message": f"Hello {current_user.username}"}
    
    Raises:
        HTTPException(401): If token is missing, invalid, expired, or user not found
        HTTPException(401): If user is inactive
    
    Args:
        credentials: HTTPBearer credentials (automatically extracted from Authorization header)
        db: Database session
        
    Returns:
        User: Authenticated User object from database
    """
    
    # Extract the token from Bearer credentials
    token = credentials.credentials
    
    # Verify the token and get payload
    payload = verify_token(token)
    
    if payload is None:
        # Token is invalid or expired
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Extract user ID from token payload
    user_id = get_user_id_from_token(token)
    
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Query database for user
    user = db.query(User).filter(User.id == user_id).first()
    
    if user is None:
        # User does not exist
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Check if user is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # User is authenticated and active
    return user