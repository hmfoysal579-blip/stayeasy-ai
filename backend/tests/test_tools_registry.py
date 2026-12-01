"""Phase 7.1 — Tool architecture tests."""
import dataclasses
import pytest

from backend.app.tools.types import (
    ToolCategory, ToolDefinition, ToolCall, ToolResult, ToolErrorInfo,
)
from backend.app.tools.exceptions import (
    ToolError, UnknownToolError, ToolArgumentError,
    ToolAuthorizationError, ToolExecutionError,
    ToolTimeoutError, ToolLimitError,
)
from backend.app.tools.registry import ToolRegistry, tool_registry


def _make_def(name="read_rooms", category=ToolCategory.READ):
    return ToolDefinition(
        name=name, description="Test tool", category=category,
    )


class TestToolCategory:
    def test_read_value(self):
        assert ToolCategory.READ.value == "read"

    def test_action_value(self):
        assert ToolCategory.ACTION.value == "action"

    def test_is_str_enum(self):
        assert isinstance(ToolCategory.READ, str)


class TestToolDefinition:
    def test_fields_present(self):
        d = _make_def()
        assert d.name == "read_rooms"
        assert d.description == "Test tool"
        assert d.category == ToolCategory.READ
        assert d.args_model is None
        assert d.handler is None

    def test_frozen_name(self):
        d = _make_def()
        with pytest.raises(dataclasses.FrozenInstanceError):
            d.name = "other"

    def test_frozen_description(self):
        d = _make_def()
        with pytest.raises(dataclasses.FrozenInstanceError):
            d.description = "changed"


class TestCallResultError:
    def test_tool_call_defaults(self):
        c = ToolCall(tool_name="x_y")
        assert c.arguments == {}

    def test_tool_call_with_args(self):
        c = ToolCall(tool_name="x_y", arguments={"k": 1})
        assert c.arguments == {"k": 1}

    def test_tool_result_success(self):
        r = ToolResult(tool_name="x_y", success=True, output={"ok": 1})
        assert r.success is True and r.error is None

    def test_tool_result_failure(self):
        err = ToolErrorInfo(code="E", message="m")
        r = ToolResult(tool_name="x_y", success=False, error=err)
        assert r.error is err and r.output is None

    def test_error_info(self):
        e = ToolErrorInfo(code="E", message="m", details={"k": "v"})
        assert e.code == "E" and e.details == {"k": "v"}


class TestRegistryEmpty:
    def test_new_registry_empty(self):
        assert ToolRegistry().all() == []


class TestRegistryRegisterLookup:
    def test_register_and_lookup(self):
        r = ToolRegistry(); d = _make_def()
        r.register(d)
        assert r.lookup("read_rooms") is d

    def test_register_multiple(self):
        r = ToolRegistry()
        a = _make_def("alpha_tool"); b = _make_def("beta_tool")
        r.register(a); r.register(b)
        assert r.all() == [a, b]

    def test_lookup_unknown(self):
        with pytest.raises(UnknownToolError):
            ToolRegistry().lookup("missing_tool")

    def test_listing_preserves_insertion_order(self):
        r = ToolRegistry()
        names = ["one_a", "two_b", "three_c"]
        for n in names: r.register(_make_def(n))
        assert [t.name for t in r.all()] == names


class TestRegistryDuplicates:
    def test_duplicate_rejected(self):
        r = ToolRegistry(); r.register(_make_def("dup_tool"))
        with pytest.raises(ToolError):
            r.register(_make_def("dup_tool"))


class TestRegistryInvalidNames:
    @pytest.mark.parametrize("bad", [
        "", "A_tool", "1tool", "_tool",
        "has-hyphen", "has space", "has.dot", "a.b.c",
        "a", "a" * 65,
    ])
    def test_invalid_name_rejected(self, bad):
        d = ToolDefinition(
            name=bad, description="d", category=ToolCategory.READ,
        )
        with pytest.raises(ToolError):
            ToolRegistry().register(d)

    @pytest.mark.parametrize("good", [
        "ab", "a_b", "read_rooms", "get_guest", "a" * 64,
    ])
    def test_valid_name_accepted(self, good):
        r = ToolRegistry(); d = _make_def(good)
        r.register(d)
        assert r.lookup(good) is d

    def test_dotted_name_rejected(self):
        d = ToolDefinition(
            name="hotel.rooms.list",
            description="d", category=ToolCategory.READ,
        )
        with pytest.raises(ToolError):
            ToolRegistry().register(d)


class TestRegistryInvalidDefinition:
    def test_non_definition_rejected(self):
        with pytest.raises(ToolError):
            ToolRegistry().register("not a definition")

    def test_none_rejected(self):
        with pytest.raises(ToolError):
            ToolRegistry().register(None)


class TestProductionSingleton:
    def test_singleton_is_registry(self):
        assert isinstance(tool_registry, ToolRegistry)

    def test_singleton_has_valid_tools(self):
        """Phase 7.3: registry may contain READ and ACTION tools only."""
        from backend.app.tools.definitions import (
            register_read_tools, register_action_tools,
        )
        register_read_tools()
        register_action_tools()
        from backend.app.tools.registry import tool_registry as tr
        assert len(tr.all()) > 0
        assert all(
            d.category in (ToolCategory.READ, ToolCategory.ACTION)
            for d in tr.all()
        )


class TestExceptionHierarchy:
    def test_all_inherit_tool_error(self):
        assert issubclass(UnknownToolError, ToolError)
        assert issubclass(ToolArgumentError, ToolError)
        assert issubclass(ToolAuthorizationError, ToolError)
        assert issubclass(ToolExecutionError, ToolError)
        assert issubclass(ToolTimeoutError, ToolError)
        assert issubclass(ToolLimitError, ToolError)

    def test_tool_error_inherits_exception(self):
        assert issubclass(ToolError, Exception)
