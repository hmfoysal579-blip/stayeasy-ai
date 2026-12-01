"""Security module. Handles password hashing, verification, authentication, roles, and permissions."""

from backend.app.security.password import hash_password, verify_password
from backend.app.security.token import create_access_token, verify_token, get_user_id_from_token
from backend.app.security.dependencies import get_current_user, security
from backend.app.security.roles import Role, DEFAULT_ROLE, ALL_ROLES, is_valid_role, get_role_display_name
from backend.app.security.role_dependencies import require_role, require_admin
from backend.app.security.permissions import (
    Permission,
    ROLE_PERMISSIONS,
    get_role_permissions,
    has_permission,
    is_valid_permission,
    get_permission_display_name,
    get_permission_matrix,
)

__all__ = [
    # Password and Token
    "hash_password",
    "verify_password",
    "create_access_token",
    "verify_token",
    "get_user_id_from_token",
    
    # Authentication
    "get_current_user",
    "security",
    
    # Roles
    "Role",
    "DEFAULT_ROLE",
    "ALL_ROLES",
    "is_valid_role",
    "get_role_display_name",
    "require_role",
    "require_admin",
    
    # Permissions
    "Permission",
    "ROLE_PERMISSIONS",
    "get_role_permissions",
    "has_permission",
    "is_valid_permission",
    "get_permission_display_name",
    "get_permission_matrix",
]