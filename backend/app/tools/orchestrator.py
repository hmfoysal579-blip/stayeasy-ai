"""Phase 7.2 — Orchestrate provider tool calls for one chat turn."""
import inspect
import logging
import time

from sqlalchemy.orm import Session

from backend.app.ai.exceptions import OpenRouterResponseError
from backend.app.ai.openrouter import OpenRouterClient
from backend.app.database.models.user import User
from backend.app.tools.constants import (
    MAX_TOOL_CALLS_PER_TURN,
    MAX_TOOL_ITERATIONS,
    TOTAL_TOOL_TIME_LIMIT_SECONDS,
)
from backend.app.tools.exceptions import ToolError
from backend.app.tools.executor import execute_tool_call
from backend.app.tools.formatter import format_tool_result
from backend.app.tools.parser import parse_tool_calls
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory, ToolErrorInfo, ToolResult


logger = logging.getLogger(__name__)

_tools_initialized = False


def _ensure_tools_registered() -> None:
    global _tools_initialized
    if _tools_initialized:
        return
    from backend.app.tools.definitions import register_read_tools, register_action_tools
    register_read_tools()
    register_action_tools()
    _tools_initialized = True


def _build_tool_specs() -> list[dict]:
    specs = []
    for d in tool_registry.all():
        params: dict = {
            "type": "object", "properties": {}, "additionalProperties": False,
        }
        if d.args_model is not None and hasattr(d.args_model, "model_json_schema"):
            try:
                params = d.args_model.model_json_schema()
            except Exception:
                pass
        specs.append({
            "type": "function",
            "function": {
                "name": d.name,
                "description": d.description,
                "parameters": params,
            },
        })
    return specs


def _client_supports_tools(client) -> bool:
    """Return True if chat_completion accepts `tools` or **kwargs."""
    try:
        sig = inspect.signature(client.chat_completion)
    except (TypeError, ValueError):
        return True
    for p in sig.parameters.values():
        if p.kind == p.VAR_KEYWORD:
            return True
        if p.name == "tools":
            return True
    return False



async def _dispatch_tool_call(call, db, current_user, pending_confirmations_out):
    """Phase 7.4: ACTION tools create a pending confirmation instead of executing.

    If pending_confirmations_out is None, fall back to legacy behavior
    (executor rejects ACTION).
    """
    if pending_confirmations_out is None:
        return await execute_tool_call(call, db, current_user)

    from backend.app.tools.exceptions import UnknownToolError
    try:
        definition = tool_registry.lookup(call.name)
    except UnknownToolError:
        return await execute_tool_call(call, db, current_user)

    if definition.category != ToolCategory.ACTION:
        return await execute_tool_call(call, db, current_user)

    from backend.app.confirmations.service import create_confirmation
    from backend.app.confirmations.exceptions import ConfirmationError
    from backend.app.database.schemas.tool_confirmation import PendingConfirmationRef
    from backend.app.confirmations.summaries import build_summary
    from backend.app.confirmations.service import to_public_response

    try:
        conf = create_confirmation(db, current_user, call.name, call.arguments)
    except ConfirmationError as exc:
        return ToolResult(
            tool_name=call.name, success=False,
            error=ToolErrorInfo(code=exc.code, message=exc.message),
        )
    except Exception as exc:
        logger.warning("Confirmation creation failed for %s: %s",
                        call.name, type(exc).__name__)
        return ToolResult(
            tool_name=call.name, success=False,
            error=ToolErrorInfo(code="confirmation_failed",
                                message="Could not create confirmation request"),
        )

    public = to_public_response(conf)
    pending_confirmations_out.append(PendingConfirmationRef(
        id=public.id,
        tool_name=public.tool_name,
        summary=public.summary,
        expires_at=public.expires_at,
    ))

    return ToolResult(
        tool_name=call.name, success=True,
        output={
            "status": "pending_approval",
            "confirmation_id": conf.id,
            "message": "This action requires user approval before it can execute.",
        },
    )

async def _run_loop(client, initial_messages, tool_specs, supports_tools,
                     current_user, db, pending_confirmations_out=None) -> tuple[str, str]:
    started_at = time.monotonic()
    total_calls = 0
    current_messages = list(initial_messages)

    for _ in range(MAX_TOOL_ITERATIONS):
        if tool_specs and supports_tools:
            data = await client.chat_completion(
                current_messages, tools=tool_specs, tool_choice="auto",
            )
        else:
            data = await client.chat_completion(current_messages)

        try:
            calls = parse_tool_calls(data)
        except ToolError as exc:
            raise OpenRouterResponseError(
                f"Malformed provider tool_calls: {exc}"
            ) from None
        if not calls:
            try:
                msg = data["choices"][0]["message"]
            except (KeyError, IndexError, TypeError):
                raise OpenRouterResponseError(
                    "Provider response missing message"
                ) from None
            content = msg.get("content") if isinstance(msg, dict) else None
            if not isinstance(content, str) or not content.strip():
                raise OpenRouterResponseError(
                    "Provider returned empty assistant content"
                )
            model = data.get("model") if isinstance(data, dict) else None
            if not isinstance(model, str) or not model:
                model = "unknown"
            return content, model

        if total_calls + len(calls) > MAX_TOOL_CALLS_PER_TURN:
            raise OpenRouterResponseError(
                "Tool call count exceeded per-turn limit"
            )

        assistant_msg = data["choices"][0]["message"]
        current_messages.append({
            "role": "assistant",
            "content": assistant_msg.get("content"),
            "tool_calls": assistant_msg.get("tool_calls"),
        })

        for call in calls:
            if time.monotonic() - started_at > TOTAL_TOOL_TIME_LIMIT_SECONDS:
                raise OpenRouterResponseError(
                    "Total tool time limit exceeded"
                )
            total_calls += 1
            result = await _dispatch_tool_call(call, db, current_user, pending_confirmations_out)
            current_messages.append({
                "role": "tool",
                "tool_call_id": call.call_id,
                "content": format_tool_result(result),
            })

    raise OpenRouterResponseError(
        "Maximum tool iterations exceeded without final answer"
    )


async def orchestrate_chat(
    messages: list[dict],
    current_user: User,
    db: Session,
    client: OpenRouterClient | None = None,
    pending_confirmations_out: list | None = None,
) -> tuple[str, str]:
    """Run chat with tool support. Returns (final_content, model).

    If `client` is provided (already entered context), used directly.
    Otherwise a new OpenRouterClient context is opened.
    """
    _ensure_tools_registered()
    tool_specs = _build_tool_specs()

    if client is not None:
        supports = _client_supports_tools(client)
        return await _run_loop(client, messages, tool_specs, supports,
                                current_user, db, pending_confirmations_out)

    async with OpenRouterClient() as c:
        supports = _client_supports_tools(c)
        return await _run_loop(c, messages, tool_specs, supports,
                                current_user, db, pending_confirmations_out)
