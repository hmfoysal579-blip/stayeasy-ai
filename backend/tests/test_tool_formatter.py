"""Phase 7.2 — Formatter tests."""
import json
from backend.app.tools.constants import MAX_TOOL_RESULT_CHARS
from backend.app.tools.formatter import format_tool_result
from backend.app.tools.types import ToolErrorInfo, ToolResult


class TestSuccess:
    def test_simple_dict(self):
        r = ToolResult(tool_name="x", success=True, output={"a": 1})
        s = format_tool_result(r)
        parsed = json.loads(s)
        assert parsed["success"] is True
        assert parsed["data"] == {"a": 1}

    def test_list_output(self):
        r = ToolResult(tool_name="x", success=True, output=[1, 2, 3])
        assert json.loads(format_tool_result(r))["data"] == [1, 2, 3]

    def test_none_output(self):
        r = ToolResult(tool_name="x", success=True, output=None)
        assert json.loads(format_tool_result(r))["data"] is None


class TestError:
    def test_error_payload(self):
        e = ToolErrorInfo(code="E1", message="bad")
        r = ToolResult(tool_name="x", success=False, error=e)
        parsed = json.loads(format_tool_result(r))
        assert parsed["success"] is False
        assert parsed["error"]["code"] == "E1"

    def test_no_error_obj(self):
        r = ToolResult(tool_name="x", success=False, error=None)
        parsed = json.loads(format_tool_result(r))
        assert parsed["error"]["code"] == "unknown"


class TestBounding:
    def test_oversize_truncated(self):
        big = "x" * (MAX_TOOL_RESULT_CHARS + 1000)
        r = ToolResult(tool_name="x", success=True, output=big)
        parsed = json.loads(format_tool_result(r))
        assert parsed["truncated"] is True
        assert len(format_tool_result(r)) <= MAX_TOOL_RESULT_CHARS + 200

    def test_undersize_not_truncated(self):
        r = ToolResult(tool_name="x", success=True, output="small")
        assert "truncated" not in format_tool_result(r)
