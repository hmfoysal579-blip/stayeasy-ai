"""Phase 7.2/7.3 — Authorize tool invocation for the authenticated user."""
from backend.app.database.models.user import User
from backend.app.security.permissions import Permission, has_permission
from backend.app.tools.exceptions import ToolAuthorizationError
from backend.app.tools.types import ToolDefinition


TOOL_PERMISSIONS: dict[str, tuple[str, bool]] = {
    # Read tools
    "rooms_list": (Permission.ROOM_VIEW.value, True),
    "room_get": (Permission.ROOM_VIEW.value, True),
    "reservations_list": (Permission.RESERVATION_VIEW.value, True),
    "reservation_get": (Permission.RESERVATION_VIEW.value, True),
    "housekeeping_tasks_list": (Permission.HOUSEKEEPING_VIEW.value, True),
    "maintenance_tasks_list": (Permission.MAINTENANCE_VIEW.value, True),
    # Phase 7.3 action tools
    "room_status_update": (Permission.ROOM_UPDATE.value, True),
    "housekeeping_task_create": (Permission.HOUSEKEEPING_UPDATE.value, True),
    "housekeeping_task_update": (Permission.HOUSEKEEPING_UPDATE.value, True),
    "maintenance_request_create": (Permission.MAINTENANCE_CREATE.value, True),
    "maintenance_request_update": (Permission.MAINTENANCE_UPDATE.value, True),
}


def authorize(definition: ToolDefinition, current_user: User) -> None:
    """Enforce permission + hotel scope. Raises ToolAuthorizationError."""
    entry = TOOL_PERMISSIONS.get(definition.name)
    if entry is None:
        raise ToolAuthorizationError(
            f"Tool {definition.name!r} has no authorization policy"
        )
    required_perm, hotel_scoped = entry
    if hotel_scoped and current_user.hotel_id is None:
        raise ToolAuthorizationError(
            f"Tool {definition.name!r} requires a hotel-scoped user"
        )
    if not has_permission(current_user.role, required_perm):
        raise ToolAuthorizationError(
            f"Role {current_user.role!r} cannot use {definition.name!r}"
        )
