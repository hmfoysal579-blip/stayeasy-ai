"""Phase 7.2 — Parser tests."""
import json
import pytest
from backend.app.tools.exceptions import ToolError
from backend.app.tools.parser import parse_tool_calls


def _resp(calls=None):
    m = {"role": "assistant", "content": None}
    if calls is not None: m["tool_calls"] = calls
    return {"choices": [{"message": m}]}


def _call(cid="c1", name="rooms_list", args="{}"):
    return {"id": cid, "type": "function",
            "function": {"name": name, "arguments": args}}


class TestEmpty:
    def test_no_calls(self):
        assert parse_tool_calls(_resp()) == []

    def test_content_only(self):
        resp = {"choices": [{"message": {"role": "assistant", "content": "hi"}}]}
        assert parse_tool_calls(resp) == []


class TestValid:
    def test_single(self):
        calls = parse_tool_calls(_resp([_call()]))
        assert len(calls) == 1
        assert calls[0].name == "rooms_list"
        assert calls[0].call_id == "c1"

    def test_args_parsed(self):
        calls = parse_tool_calls(_resp([_call(args=json.dumps({"limit": 5}))]))
        assert calls[0].arguments == {"limit": 5}

    def test_multiple(self):
        calls = parse_tool_calls(_resp([
            _call(cid="c1", name="rooms_list"),
            _call(cid="c2", name="room_get", args='{"room_number":"1"}'),
        ]))
        assert [c.call_id for c in calls] == ["c1", "c2"]


class TestInvalid:
    def test_missing_id(self):
        bad = [{"type": "function", "function": {"name": "x", "arguments": "{}"}}]
        with pytest.raises(ToolError):
            parse_tool_calls(_resp(bad))

    def test_missing_name(self):
        bad = [{"id": "c1", "type": "function", "function": {"arguments": "{}"}}]
        with pytest.raises(ToolError):
            parse_tool_calls(_resp(bad))

    def test_bad_json(self):
        with pytest.raises(ToolError):
            parse_tool_calls(_resp([_call(args="{broken")]))

    def test_args_not_object(self):
        with pytest.raises(ToolError):
            parse_tool_calls(_resp([_call(args="[1,2]")]))

    def test_malformed_response(self):
        with pytest.raises(ToolError):
            parse_tool_calls({})

    def test_bad_type(self):
        bad = [{"id": "c1", "type": "other",
                "function": {"name": "x", "arguments": "{}"}}]
        with pytest.raises(ToolError):
            parse_tool_calls(_resp(bad))
