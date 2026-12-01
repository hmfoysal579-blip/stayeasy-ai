"""Phase 7.2 — Execute a single validated+authorized READ tool call."""
import asyncio
import logging

from sqlalchemy.orm import Session

from backend.app.database.models.user import User
from backend.app.tools.authorizer import authorize
from backend.app.tools.constants import TOOL_EXECUTION_TIMEOUT_SECONDS
from backend.app.tools.exceptions import (
    ToolAuthorizationError,
    ToolError,
    UnknownToolError,
)
from backend.app.tools.parser import ParsedToolCall
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory, ToolErrorInfo, ToolResult
from backend.app.tools.validator import validate_arguments


logger = logging.getLogger(__name__)


def _err(code: str, message: str) -> ToolErrorInfo:
    return ToolErrorInfo(code=code, message=message)


async def execute_tool_call(
    call: ParsedToolCall,
    db: Session,
    current_user: User,
    timeout_seconds: float = TOOL_EXECUTION_TIMEOUT_SECONDS,
) -> ToolResult:
    """Execute one tool call. Never raises; returns ToolResult."""
    try:
        definition = tool_registry.lookup(call.name)
    except UnknownToolError as exc:
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("unknown_tool", str(exc)))

    if definition.category != ToolCategory.READ:
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("forbidden_category",
                                     "Action tools require human confirmation (Phase 7.4 not yet implemented). No AI-originated action may execute."))

    try:
        args = validate_arguments(definition, call.arguments)
    except ToolError as exc:
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("invalid_arguments", str(exc)))

    try:
        authorize(definition, current_user)
    except ToolAuthorizationError as exc:
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("unauthorized", str(exc)))

    handler = definition.handler
    if handler is None:
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("no_handler", "Tool has no handler"))

    try:
        raw = await asyncio.wait_for(
            _invoke(handler, db, current_user, args),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("timeout", "Tool execution timed out"))
    except Exception as exc:
        logger.warning("Tool %s handler failed: %s",
                       call.name, type(exc).__name__)
        return ToolResult(tool_name=call.name, success=False,
                          error=_err("execution_failed", "Tool execution failed"))

    return ToolResult(tool_name=call.name, success=True, output=raw)


async def _invoke(handler, db, current_user, args_model):
    kwargs = args_model.model_dump()
    result = handler(db=db, current_user=current_user, **kwargs)
    if asyncio.iscoroutine(result):
        result = await result
    return result
