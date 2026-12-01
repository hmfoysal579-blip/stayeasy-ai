"""Phase 7.2 — Format ToolResult into a bounded provider-safe string."""
import json

from backend.app.tools.constants import MAX_TOOL_RESULT_CHARS
from backend.app.tools.types import ToolResult


def format_tool_result(result: ToolResult) -> str:
    if result.success:
        payload = {"success": True, "data": result.output}
    else:
        payload = {
            "success": False,
            "error": {
                "code": result.error.code if result.error else "unknown",
                "message": result.error.message if result.error else "failed",
            },
        }
    try:
        serialized = json.dumps(payload, default=str, ensure_ascii=False)
    except Exception:
        return json.dumps(
            {"success": False, "error": {"code": "serialize_error",
             "message": "Could not serialize result"}}
        )
    if len(serialized) > MAX_TOOL_RESULT_CHARS:
        return json.dumps({
            "success": result.success,
            "truncated": True,
            "message": "Tool result exceeded size limit",
        })
    return serialized
