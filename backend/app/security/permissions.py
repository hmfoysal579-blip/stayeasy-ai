"""Centralized permission definitions and role-permission mapping for StayEasy.ai."""

from enum import Enum
from typing import Dict, Set
from backend.app.security.roles import Role


class Permission(str, Enum):
    """
    Centralized permission definitions for StayEasy.ai.
    
    Permissions follow the format: "resource.action"
    Example: "guest.create", "room.view", "report.export"
    
    This is the single source of truth for all permissions in the system.
    """
    
    # ============================================================================
    # USER MANAGEMENT PERMISSIONS
    # ============================================================================
    USER_VIEW = "user.view"
    USER_CREATE = "user.create"
    USER_UPDATE = "user.update"
    USER_DELETE = "user.delete"

     # Hotel management
        # Hotel management
    HOTEL_VIEW = "hotel.view"
    HOTEL_CREATE = "hotel.create"
    HOTEL_UPDATE = "hotel.update"
    HOTEL_DELETE = "hotel.delete"
    # ============================================================================
    # ROOM MANAGEMENT PERMISSIONS
    # ============================================================================
    ROOM_VIEW = "room.view"
    ROOM_CREATE = "room.create"
    ROOM_UPDATE = "room.update"
    ROOM_DELETE = "room.delete"
    
    # ============================================================================
    # GUEST MANAGEMENT PERMISSIONS
    # ============================================================================
    GUEST_VIEW = "guest.view"
    GUEST_CREATE = "guest.create"
    GUEST_UPDATE = "guest.update"
    GUEST_DELETE = "guest.delete"
    
    # ============================================================================
    # RESERVATION MANAGEMENT PERMISSIONS
    # ============================================================================
    RESERVATION_VIEW = "reservation.view"
    RESERVATION_CREATE = "reservation.create"
    RESERVATION_UPDATE = "reservation.update"
    RESERVATION_CANCEL = "reservation.cancel"
    
    # ============================================================================
    # HOUSEKEEPING PERMISSIONS
    # ============================================================================
    HOUSEKEEPING_VIEW = "housekeeping.view"
    HOUSEKEEPING_UPDATE = "housekeeping.update"
    
    # ============================================================================
    # MAINTENANCE PERMISSIONS
    # ============================================================================
    MAINTENANCE_VIEW = "maintenance.view"
    MAINTENANCE_CREATE = "maintenance.create"
    MAINTENANCE_UPDATE = "maintenance.update"
    
    # ============================================================================
    # RESTAURANT PERMISSIONS
    # ============================================================================
    RESTAURANT_VIEW = "restaurant.view"
    RESTAURANT_CREATE = "restaurant.create"
    RESTAURANT_UPDATE = "restaurant.update"
    
    # ============================================================================
    # REPORT AND ANALYTICS PERMISSIONS
    # ============================================================================
    REPORT_VIEW = "report.view"
    REPORT_EXPORT = "report.export"
    NOTIFICATION_VIEW = "notification.view"
    NOTIFICATION_CREATE = "notification.create"
    NOTIFICATION_UPDATE = "notification.update"
    # ============================================================================
    # ROOM SERVICE PERMISSIONS
    # ============================================================================
    ROOM_SERVICE_VIEW = "room_service.view"
    ROOM_SERVICE_CREATE = "room_service.create"
    ROOM_SERVICE_UPDATE = "room_service.update"

    # ============================================================================
    # COMPLAINT PERMISSIONS
    # ============================================================================
    COMPLAINT_VIEW = "complaint.view"
    COMPLAINT_CREATE = "complaint.create"
    COMPLAINT_UPDATE = "complaint.update"


# ============================================================================
# ROLE → PERMISSION MAPPING
# ============================================================================
# This is the authoritative mapping of roles to permissions.
# Do NOT modify this without careful consideration of security implications.
# ============================================================================

ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    # ========================================================================
    # ADMIN ROLE — Full system access
    # ========================================================================
    Role.ADMIN.value: {
        # User Management
        Permission.USER_VIEW.value,
        Permission.USER_CREATE.value,
        Permission.USER_UPDATE.value,
        Permission.USER_DELETE.value,
        
        # Room Management
        Permission.ROOM_VIEW.value,
        Permission.ROOM_CREATE.value,
        Permission.ROOM_UPDATE.value,
        Permission.ROOM_DELETE.value,
        
        # Guest Management
        Permission.GUEST_VIEW.value,
        Permission.GUEST_CREATE.value,
        Permission.GUEST_UPDATE.value,
        Permission.GUEST_DELETE.value,
        
        # Reservation Management
        Permission.RESERVATION_VIEW.value,
        Permission.RESERVATION_CREATE.value,
        Permission.RESERVATION_UPDATE.value,
        Permission.RESERVATION_CANCEL.value,
        
        # Housekeeping
        Permission.HOUSEKEEPING_VIEW.value,
        Permission.HOUSEKEEPING_UPDATE.value,
        
        # Maintenance
        Permission.MAINTENANCE_VIEW.value,
        Permission.MAINTENANCE_CREATE.value,
        Permission.MAINTENANCE_UPDATE.value,
        
        # Restaurant
        Permission.RESTAURANT_VIEW.value,
        Permission.RESTAURANT_CREATE.value,
        Permission.RESTAURANT_UPDATE.value,
        
        # Reports
        Permission.REPORT_VIEW.value,
        Permission.REPORT_EXPORT.value,

        Permission.HOTEL_VIEW.value,
        Permission.HOTEL_CREATE.value,
        Permission.HOTEL_UPDATE.value,
        Permission.HOTEL_DELETE.value,


        # Complaints
        Permission.COMPLAINT_VIEW.value,
        Permission.COMPLAINT_CREATE.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_CREATE.value,
        Permission.NOTIFICATION_UPDATE.value,


        # Room Service
        Permission.ROOM_SERVICE_VIEW.value,
        Permission.ROOM_SERVICE_CREATE.value,
        Permission.ROOM_SERVICE_UPDATE.value,
        Permission.COMPLAINT_UPDATE.value,    },
    
    # ========================================================================
    # MANAGER ROLE — Operational management (no user deletion, no room deletion)
    # ========================================================================
    Role.MANAGER.value: {
        # User Management
        Permission.USER_VIEW.value,
        # Note: No USER_CREATE, USER_UPDATE, USER_DELETE
        
        Permission.HOTEL_VIEW.value,
        Permission.HOTEL_CREATE.value,
        Permission.HOTEL_UPDATE.value,
        Permission.HOTEL_DELETE.value,


        # Room Management
        Permission.ROOM_VIEW.value,
        Permission.ROOM_CREATE.value,
        Permission.ROOM_UPDATE.value,
        # Note: No ROOM_DELETE
        
        # Guest Management
        Permission.GUEST_VIEW.value,
        Permission.GUEST_CREATE.value,
        Permission.GUEST_UPDATE.value,
        # Note: No GUEST_DELETE
        
        # Reservation Management
        Permission.RESERVATION_VIEW.value,
        Permission.RESERVATION_CREATE.value,
        Permission.RESERVATION_UPDATE.value,
        Permission.RESERVATION_CANCEL.value,
        
        # Housekeeping
        Permission.HOUSEKEEPING_VIEW.value,
        Permission.HOUSEKEEPING_UPDATE.value,
        
        # Maintenance
        Permission.MAINTENANCE_VIEW.value,
        Permission.MAINTENANCE_CREATE.value,
        Permission.MAINTENANCE_UPDATE.value,
        
        # Restaurant
        Permission.RESTAURANT_VIEW.value,
        Permission.RESTAURANT_CREATE.value,
        Permission.RESTAURANT_UPDATE.value,
        
        # Reports
        Permission.REPORT_VIEW.value,
        Permission.REPORT_EXPORT.value,


        # Complaints
        Permission.COMPLAINT_VIEW.value,
        Permission.COMPLAINT_CREATE.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_CREATE.value,
        Permission.NOTIFICATION_UPDATE.value,


        # Room Service
        Permission.ROOM_SERVICE_VIEW.value,
        Permission.ROOM_SERVICE_CREATE.value,
        Permission.ROOM_SERVICE_UPDATE.value,
        Permission.COMPLAINT_UPDATE.value,    },
    
    # ========================================================================
    # RECEPTION ROLE — Guest-facing operations
    # ========================================================================
    Role.RECEPTION.value: {
        # Room Management
        Permission.ROOM_VIEW.value,

         # Hotel Management
        Permission.HOTEL_VIEW.value,

        
        # Guest Management
        Permission.GUEST_VIEW.value,
        Permission.GUEST_CREATE.value,
        Permission.GUEST_UPDATE.value,
        
        # Reservation Management
        Permission.RESERVATION_VIEW.value,
        Permission.RESERVATION_CREATE.value,
        Permission.RESERVATION_UPDATE.value,
        Permission.RESERVATION_CANCEL.value,


        # Complaints
        Permission.COMPLAINT_VIEW.value,
        Permission.COMPLAINT_CREATE.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_CREATE.value,
        Permission.NOTIFICATION_UPDATE.value,


        # Room Service
        Permission.ROOM_SERVICE_VIEW.value,
        Permission.ROOM_SERVICE_CREATE.value,
        Permission.COMPLAINT_UPDATE.value,    },
    
    # ========================================================================
    # HOUSEKEEPING ROLE — Room and cleaning management
    # ========================================================================
    Role.HOUSEKEEPING.value: {
        # Room Management
        Permission.ROOM_VIEW.value,
        
        # Housekeeping
        Permission.HOUSEKEEPING_VIEW.value,
        Permission.HOUSEKEEPING_UPDATE.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_UPDATE.value,
    },
    
    # ========================================================================
    # MAINTENANCE ROLE — Facility maintenance
    # ========================================================================
    Role.MAINTENANCE.value: {
        # Room Management
        Permission.ROOM_VIEW.value,
        
        # Maintenance
        Permission.MAINTENANCE_VIEW.value,
        Permission.MAINTENANCE_CREATE.value,
        Permission.MAINTENANCE_UPDATE.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_UPDATE.value,
    },
    
    # ========================================================================
    # RESTAURANT ROLE — Dining services management
    # ========================================================================
    Role.RESTAURANT.value: {
        # Restaurant
        Permission.RESTAURANT_VIEW.value,
        Permission.RESTAURANT_CREATE.value,
        Permission.RESTAURANT_UPDATE.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_UPDATE.value,


        # Room Service
        Permission.ROOM_SERVICE_VIEW.value,
        Permission.ROOM_SERVICE_UPDATE.value,
    },
    
    # ========================================================================
    # GUEST ROLE — Minimal read-only access for hotel guests
    # ========================================================================
    Role.GUEST.value: {
        # Only basic room viewing
        Permission.ROOM_VIEW.value,

        # Notifications
        Permission.NOTIFICATION_VIEW.value,
        Permission.NOTIFICATION_UPDATE.value,
    },
}


# ============================================================================
# PERMISSION CHECKING FUNCTIONS
# ============================================================================

def get_role_permissions(role: str) -> Set[str]:
    """
    Get all permissions for a given role.
    
    Args:
        role: The role value (e.g., "admin", "manager")
        
    Returns:
        Set of permission strings this role has
        
    Raises:
        ValueError: If the role is not recognized
    """
    if role not in ROLE_PERMISSIONS:
        raise ValueError(f"Unknown role: {role}")
    
    return ROLE_PERMISSIONS[role]


def has_permission(role: str, permission: str) -> bool:
    """
    Check if a role has a specific permission.
    
    This is the core permission checking function.
    It is the single source of truth for whether a user can perform an action.
    
    Args:
        role: The user's role (e.g., "admin", "manager")
        permission: The required permission (e.g., "guest.create")
        
    Returns:
        True if the role has the permission, False otherwise
    """
    try:
        permissions = get_role_permissions(role)
        return permission in permissions
    except ValueError:
        # Unknown role has no permissions
        return False


def is_valid_permission(permission: str) -> bool:
    """
    Check if a permission value is valid/defined.
    
    Args:
        permission: Permission value to check
        
    Returns:
        True if the permission is defined in the Permission enum
    """
    return permission in [p.value for p in Permission]


def get_permission_display_name(permission: str) -> str:
    """
    Get a human-readable name for a permission.
    
    Example: "guest.create" → "Create Guest"
    
    Args:
        permission: Permission value
        
    Returns:
        Display name
    """
    try:
        # Convert "guest.create" to "Create Guest"
        resource, action = permission.split(".")
        action_display = action.capitalize()
        resource_display = resource.capitalize()
        return f"{action_display} {resource_display}"
    except (ValueError, AttributeError):
        return permission


# ============================================================================
# PERMISSION MATRIX FOR VERIFICATION
# ============================================================================
# This is a reference for quickly checking the role-permission mapping.
# Format: {role: {permission: has_permission}}
# ============================================================================

def get_permission_matrix() -> Dict[str, Dict[str, bool]]:
    """
    Get a full matrix of roles and their permissions for verification/testing.
    
    Returns:
        Dictionary with roles as keys and permission dictionaries as values
    """
    matrix = {}
    
    all_permissions = [p.value for p in Permission]
    
    for role in ROLE_PERMISSIONS.keys():
        matrix[role] = {}
        for perm in all_permissions:
            matrix[role][perm] = has_permission(role, perm)
    
    return matrix