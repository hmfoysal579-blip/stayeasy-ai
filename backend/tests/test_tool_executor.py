"""Phase 7.2 — Executor tests (self-contained, temp tools)."""
import asyncio
import json
import pytest
from pydantic import BaseModel, Field

from backend.app.tools.authorizer import TOOL_PERMISSIONS
from backend.app.tools.exceptions import ToolAuthorizationError
from backend.app.tools.executor import execute_tool_call
from backend.app.tools.parser import ParsedToolCall
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory, ToolDefinition


class _TestArgs(BaseModel):
    model_config = {"extra": "forbid"}
    limit: int = Field(default=5, ge=1, le=50)


def _call(name, args=None):
    a = args or {}
    return ParsedToolCall(call_id="c1", name=name,
                          arguments_json=json.dumps(a), arguments=a)


def _user(role="admin", hotel_id=1):
    """Fake user object; executor only reads .role and .hotel_id."""
    class _U: pass
    u = _U(); u.role = role; u.hotel_id = hotel_id; return u


# ---------- fixtures ----------

@pytest.fixture
def registered_read_tool():
    """Registers a temp READ tool + auth policy; cleans up after."""
    def _handler(db, current_user, limit):
        return {"echo": limit, "hotel_id": current_user.hotel_id}

    name = "test_read_ok"
    d = ToolDefinition(name=name, description="d",
                       category=ToolCategory.READ,
                       args_model=_TestArgs, handler=_handler)
    tool_registry.register(d)
    TOOL_PERMISSIONS[name] = ("room.view", True)
    yield d
    tool_registry._tools.pop(name, None)
    TOOL_PERMISSIONS.pop(name, None)


@pytest.fixture
def registered_failing_tool():
    def _handler(db, current_user, limit):
        raise RuntimeError("boom")
    name = "test_read_fail"
    d = ToolDefinition(name=name, description="d",
                       category=ToolCategory.READ,
                       args_model=_TestArgs, handler=_handler)
    tool_registry.register(d)
    TOOL_PERMISSIONS[name] = ("room.view", True)
    yield d
    tool_registry._tools.pop(name, None)
    TOOL_PERMISSIONS.pop(name, None)


@pytest.fixture
def registered_slow_tool():
    async def _handler(db, current_user, limit):
        await asyncio.sleep(5)
        return "never"
    name = "test_read_slow"
    d = ToolDefinition(name=name, description="d",
                       category=ToolCategory.READ,
                       args_model=_TestArgs, handler=_handler)
    tool_registry.register(d)
    TOOL_PERMISSIONS[name] = ("room.view", True)
    yield d
    tool_registry._tools.pop(name, None)
    TOOL_PERMISSIONS.pop(name, None)


@pytest.fixture
def registered_action_tool():
    def _handler(db, current_user, limit):
        return "not allowed"
    name = "test_action"
    d = ToolDefinition(name=name, description="d",
                       category=ToolCategory.ACTION,
                       args_model=_TestArgs, handler=_handler)
    tool_registry.register(d)
    TOOL_PERMISSIONS[name] = ("room.update", True)
    yield d
    tool_registry._tools.pop(name, None)
    TOOL_PERMISSIONS.pop(name, None)


# ---------- tests ----------

class TestSuccess:
    @pytest.mark.asyncio
    async def test_read_tool_executes(self, registered_read_tool):
        r = await execute_tool_call(
            _call("test_read_ok", {"limit": 3}), None, _user())
        assert r.success is True
        assert r.output == {"echo": 3, "hotel_id": 1}

    @pytest.mark.asyncio
    async def test_default_args_used(self, registered_read_tool):
        r = await execute_tool_call(
            _call("test_read_ok"), None, _user())
        assert r.success is True
        assert r.output["echo"] == 5


class TestFailures:
    @pytest.mark.asyncio
    async def test_unknown_tool(self):
        r = await execute_tool_call(_call("no_such_tool"), None, _user())
        assert r.success is False
        assert r.error.code == "unknown_tool"

    @pytest.mark.asyncio
    async def test_action_rejected(self, registered_action_tool):
        r = await execute_tool_call(_call("test_action"), None, _user())
        assert r.success is False
        assert r.error.code == "forbidden_category"

    @pytest.mark.asyncio
    async def test_invalid_arguments(self, registered_read_tool):
        r = await execute_tool_call(
            _call("test_read_ok", {"hotel_id": 9}), None, _user())
        assert r.success is False
        assert r.error.code == "invalid_arguments"

    @pytest.mark.asyncio
    async def test_unauthorized_role(self, registered_read_tool):
        # restaurant role lacks ROOM_VIEW in ROLE_PERMISSIONS matrix
        r = await execute_tool_call(
            _call("test_read_ok"), None, _user(role="restaurant"))
        assert r.success is False
        assert r.error.code == "unauthorized"

    @pytest.mark.asyncio
    async def test_guest_can_view_rooms(self, registered_read_tool):
        # guest DOES have ROOM_VIEW; tool should succeed
        r = await execute_tool_call(
            _call("test_read_ok"), None, _user(role="guest"))
        assert r.success is True

    @pytest.mark.asyncio
    async def test_global_user_rejected(self, registered_read_tool):
        r = await execute_tool_call(
            _call("test_read_ok"), None, _user(hotel_id=None))
        assert r.success is False
        assert r.error.code == "unauthorized"

    @pytest.mark.asyncio
    async def test_handler_exception(self, registered_failing_tool):
        r = await execute_tool_call(
            _call("test_read_fail"), None, _user())
        assert r.success is False
        assert r.error.code == "execution_failed"
        # no exception info leaked
        assert "boom" not in r.error.message

    @pytest.mark.asyncio
    async def test_timeout(self, registered_slow_tool):
        r = await execute_tool_call(
            _call("test_read_slow"), None, _user(), timeout_seconds=0.1)
        assert r.success is False
        assert r.error.code == "timeout"

    @pytest.mark.asyncio
    async def test_no_handler(self):
        d = ToolDefinition(name="no_handler_tool", description="d",
                           category=ToolCategory.READ, args_model=_TestArgs,
                           handler=None)
        tool_registry.register(d)
        TOOL_PERMISSIONS["no_handler_tool"] = ("room.view", True)
        try:
            r = await execute_tool_call(_call("no_handler_tool"), None, _user())
            assert r.success is False
            assert r.error.code == "no_handler"
        finally:
            tool_registry._tools.pop("no_handler_tool", None)
            TOOL_PERMISSIONS.pop("no_handler_tool", None)
