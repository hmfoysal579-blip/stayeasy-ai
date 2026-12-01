"""Permission-based authorization dependencies."""

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from backend.app.database.models import User
from backend.app.security.dependencies import get_current_user
from backend.app.security.permissions import has_permission, is_valid_permission

 
def require_permission(required_permission: str):
    """
    Create a FastAPI dependency that requires a specific permission.
    
    This is a dependency factory that returns a dependency function.
    
    Usage:
        @app.get("/guest-list")
        async def list_guests(current_user: User = Depends(require_permission(Permission.GUEST_VIEW))):
            return {"message": "Guest list"}
    
    Args:
        required_permission: The permission required to access the endpoint
        
    Returns:
        An async function that can be used with Depends()
        
    Raises:
        ValueError: If the required permission is not defined
    """
    
    # Validate the required permission exists
    if not is_valid_permission(required_permission):
        raise ValueError(f"Invalid permission: {required_permission}")
    
    async def check_permission(current_user: User = Depends(get_current_user)) -> User:
        """
        Check that the current user has the required permission.
        
        Args:
            current_user: Authenticated user from get_current_user dependency
            
        Returns:
            The authenticated user if they have the required permission
            
        Raises:
            HTTPException(403): If user does not have the required permission
        """
        
        # Check if the user's role has this permission
        if not has_permission(current_user.role, required_permission):
            # User is authenticated but does not have required permission
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {required_permission}"
            )
        
        return current_user
    
    return check_permission