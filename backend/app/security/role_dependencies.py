"""Role-based authorization dependencies."""

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from backend.app.database.models import User
from backend.app.security.dependencies import get_current_user
from backend.app.security.roles import Role, is_valid_role


def require_role(required_role: str):
    """
    Create a FastAPI dependency that requires a specific role.
    
    This is a dependency factory that returns a dependency function.
    
    Usage:
        @app.get("/admin-only")
        async def admin_route(current_user: User = Depends(require_role(Role.ADMIN))):
            return {"message": "Admin access granted"}
    
    Args:
        required_role: The role required to access the endpoint
        
    Returns:
        An async function that can be used with Depends()
    """
    
    # Validate the required role
    if not is_valid_role(required_role):
        raise ValueError(f"Invalid role: {required_role}")
    
    async def check_role(current_user: User = Depends(get_current_user)) -> User:
        """
        Check that the current user has the required role.
        
        Args:
            current_user: Authenticated user from get_current_user dependency
            
        Returns:
            The authenticated user if they have the required role
            
        Raises:
            HTTPException(403): If user does not have the required role
        """
        
        if current_user.role != required_role:
            # User is authenticated but does not have required role
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this resource"
            )
        
        return current_user
    
    return check_role


async def require_admin(current_user: User = Depends(require_role(Role.ADMIN))) -> User:
    """
    Convenience dependency that requires admin role.
    
    Usage:
        @app.get("/admin-only")
        async def admin_route(current_user: User = Depends(require_admin)):
            return {"message": "Admin access granted"}
    
    Args:
        current_user: User with admin role
        
    Returns:
        The authenticated admin user
    """
    return current_user