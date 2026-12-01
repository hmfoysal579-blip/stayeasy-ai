"""Phase 7.2 — Authorizer tests."""
from unittest.mock import MagicMock
import pytest
from backend.app.tools.authorizer import authorize
from backend.app.tools.exceptions import ToolAuthorizationError
from backend.app.tools.types import ToolCategory, ToolDefinition


def _u(role="admin", hotel_id=1):
    m = MagicMock(); m.role = role; m.hotel_id = hotel_id; return m


def _d(name="rooms_list"):
    return ToolDefinition(name=name, description="d", category=ToolCategory.READ)


class TestAllowed:
    @pytest.mark.parametrize("role", ["admin", "manager", "reception"])
    def test_rooms(self, role):
        authorize(_d("rooms_list"), _u(role=role))

    def test_housekeeping_view(self):
        authorize(_d("housekeeping_tasks_list"), _u(role="housekeeping"))

    def test_maintenance_view(self):
        authorize(_d("maintenance_tasks_list"), _u(role="maintenance"))

    def test_reservations_admin(self):
        authorize(_d("reservations_list"), _u(role="admin"))


class TestRejected:
    def test_guest_cannot_list_rooms(self):
        # guest has ROOM_VIEW permission -> should pass permission check
        # but hotel_id=1 so it works. This case tests a tool the guest lacks.
        with pytest.raises(ToolAuthorizationError):
            authorize(_d("reservations_list"), _u(role="guest", hotel_id=1))

    def test_restaurant_cannot_list_reservations(self):
        with pytest.raises(ToolAuthorizationError):
            authorize(_d("reservations_list"), _u(role="restaurant", hotel_id=1))

    def test_housekeeping_cannot_list_reservations(self):
        with pytest.raises(ToolAuthorizationError):
            authorize(_d("reservations_list"),
                      _u(role="housekeeping", hotel_id=1))

    def test_global_user_rejected(self):
        with pytest.raises(ToolAuthorizationError):
            authorize(_d("rooms_list"), _u(role="admin", hotel_id=None))

    def test_unknown_tool_no_policy(self):
        with pytest.raises(ToolAuthorizationError):
            authorize(_d("mystery"), _u(role="admin"))


class TestPermissionsMatrixConsistency:
    """Verify every registered tool permission actually exists in the enum."""
    def test_all_tool_permissions_are_defined(self):
        from backend.app.security.permissions import is_valid_permission
        from backend.app.tools.authorizer import TOOL_PERMISSIONS
        for name, (perm, _) in TOOL_PERMISSIONS.items():
            assert is_valid_permission(perm), f"{name} -> {perm} is invalid"
