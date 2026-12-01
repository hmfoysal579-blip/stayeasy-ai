"""Round 2 — verify action permission entries in authorizer."""
import pytest
from unittest.mock import MagicMock

from backend.app.tools.authorizer import TOOL_PERMISSIONS, authorize
from backend.app.tools.exceptions import ToolAuthorizationError
from backend.app.tools.types import ToolCategory, ToolDefinition


ACTION_EXPECTED_PERMS = {
    "room_status_update": "room.update",
    "housekeeping_task_create": "housekeeping.update",
    "housekeeping_task_update": "housekeeping.update",
    "maintenance_request_create": "maintenance.create",
    "maintenance_request_update": "maintenance.update",
}


def _u(role, hotel_id=1):
    m = MagicMock(); m.role = role; m.hotel_id = hotel_id; return m


def _d(name):
    return ToolDefinition(name=name, description="d", category=ToolCategory.ACTION)


class TestPermissionEntries:
    def test_all_five_present(self):
        for name in ACTION_EXPECTED_PERMS:
            assert name in TOOL_PERMISSIONS, f"{name} missing from TOOL_PERMISSIONS"

    def test_all_permissions_correct(self):
        for name, expected in ACTION_EXPECTED_PERMS.items():
            assert TOOL_PERMISSIONS[name][0] == expected, f"{name} has wrong perm"

    def test_all_hotel_scoped(self):
        for name in ACTION_EXPECTED_PERMS:
            assert TOOL_PERMISSIONS[name][1] is True, f"{name} must be hotel-scoped"

    def test_all_permissions_valid_in_enum(self):
        from backend.app.security.permissions import is_valid_permission
        for name, (perm, _) in TOOL_PERMISSIONS.items():
            assert is_valid_permission(perm), f"{name} -> {perm} invalid"


class TestAuthorizeBehavior:
    @pytest.mark.parametrize("name,role", [
        ("room_status_update", "admin"),
        ("room_status_update", "manager"),
        ("housekeeping_task_create", "admin"),
        ("housekeeping_task_create", "manager"),
        ("housekeeping_task_create", "housekeeping"),
        ("housekeeping_task_update", "housekeeping"),
        ("maintenance_request_create", "admin"),
        ("maintenance_request_create", "manager"),
        ("maintenance_request_create", "maintenance"),
        ("maintenance_request_update", "maintenance"),
    ])
    def test_authorized(self, name, role):
        authorize(_d(name), _u(role=role))

    @pytest.mark.parametrize("name,role", [
        ("room_status_update", "reception"),
        ("room_status_update", "guest"),
        ("housekeeping_task_create", "reception"),
        ("housekeeping_task_create", "guest"),
        ("maintenance_request_create", "housekeeping"),
        ("maintenance_request_create", "guest"),
    ])
    def test_denied(self, name, role):
        with pytest.raises(ToolAuthorizationError):
            authorize(_d(name), _u(role=role))

    @pytest.mark.parametrize("name", list(ACTION_EXPECTED_PERMS))
    def test_global_user_denied(self, name):
        with pytest.raises(ToolAuthorizationError):
            authorize(_d(name), _u(role="admin", hotel_id=None))
