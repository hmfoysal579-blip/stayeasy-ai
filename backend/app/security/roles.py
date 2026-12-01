"""Centralized role definitions for StayEasy.ai."""

from enum import Enum


class Role(str, Enum):
    """
    User roles in StayEasy.ai system.
    
    Each role represents a user type with different responsibilities.
    
    Note: This defines ROLES (who is the user).
    Specific permissions (what can the user do) belong to STEP 2.4.
    """
    
    # Administrative role - full system access
    ADMIN = "admin"
    
    # Manager role - oversees hotel operations
    MANAGER = "manager"
    
    # Reception role - handles check-ins, reservations, guests
    RECEPTION = "reception"
    
    # Housekeeping role - manages room cleaning and maintenance
    HOUSEKEEPING = "housekeeping"
    
    # Maintenance role - handles facility maintenance
    MAINTENANCE = "maintenance"
    
    # Restaurant role - manages dining services
    RESTAURANT = "restaurant"
    
    # Guest role - basic user, typically guests of the hotel
    GUEST = "guest"


# Default role for new users
DEFAULT_ROLE = Role.GUEST

# All valid roles
ALL_ROLES = [role.value for role in Role]


def is_valid_role(role: str) -> bool:
    """
    Check if a role value is valid.
    
    Args:
        role: Role value to check
        
    Returns:
        True if role is in the defined Role enum, False otherwise
    """
    return role in ALL_ROLES


def get_role_display_name(role: str) -> str:
    """
    Get a display-friendly name for a role.
    
    Args:
        role: Role value
        
    Returns:
        Display name (e.g., "admin" → "Admin")
    """
    try:
        return Role(role).name.capitalize()
    except ValueError:
        return role.capitalize()