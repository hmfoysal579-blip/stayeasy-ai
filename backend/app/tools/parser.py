"""Phase 7.2 — Parse provider tool_calls. Never executes anything."""
import json
from dataclasses import dataclass

from backend.app.tools.exceptions import ToolError


@dataclass(frozen=True)
class ParsedToolCall:
    call_id: str
    name: str
    arguments_json: str
    arguments: dict


def parse_tool_calls(provider_response: dict) -> list[ParsedToolCall]:
    """Extract tool_calls from a provider response. Returns [] if none.
    Raises ToolError for malformed structures. Never executes anything."""
    if not isinstance(provider_response, dict):
        raise ToolError("Provider response is not a dict")
    choices = provider_response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ToolError("Provider response missing choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise ToolError("Provider choice is not a dict")
    message = first.get("message")
    if not isinstance(message, dict):
        raise ToolError("Provider message is not a dict")
    raw_calls = message.get("tool_calls")
    if raw_calls is None:
        return []
    if not isinstance(raw_calls, list):
        raise ToolError("tool_calls is not a list")

    parsed: list[ParsedToolCall] = []
    for raw in raw_calls:
        if not isinstance(raw, dict):
            raise ToolError("tool_call is not a dict")
        call_id = raw.get("id")
        if not isinstance(call_id, str) or not call_id:
            raise ToolError("tool_call missing id")
        if raw.get("type", "function") != "function":
            raise ToolError("Unsupported tool_call type")
        fn = raw.get("function")
        if not isinstance(fn, dict):
            raise ToolError("tool_call missing function")
        name = fn.get("name")
        if not isinstance(name, str) or not name:
            raise ToolError("tool_call missing function name")
        args_json = fn.get("arguments")
        if not isinstance(args_json, str):
            raise ToolError("tool_call arguments must be a JSON string")
        try:
            args = json.loads(args_json) if args_json.strip() else {}
        except json.JSONDecodeError:
            raise ToolError("tool_call arguments not valid JSON") from None
        if not isinstance(args, dict):
            raise ToolError("tool_call arguments must decode to a dict")
        parsed.append(ParsedToolCall(
            call_id=call_id, name=name,
            arguments_json=args_json, arguments=args,
        ))
    return parsed
