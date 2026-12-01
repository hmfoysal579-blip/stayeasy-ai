"""Phase 7.1 — Tool architecture types.

Metadata structures for tools. No parsing, validation, authorization,
execution, or orchestration is implemented here.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional


class ToolCategory(str, Enum):
    """Classification of a tool by side-effect behavior.

    READ   — performs only reads; safe for autonomous invocation.
    ACTION — may mutate state or have side effects; may require confirmation.
    """
    READ = "read"
    ACTION = "action"


@dataclass(frozen=True)
class ToolDefinition:
    """Immutable metadata for a registered tool.

    Fields:
        name: snake_case identifier, matching ^[a-z][a-z0-9_]{1,63}$
        description: short human-readable description
        category: ToolCategory classification
        args_model: optional argument schema (Pydantic model class in 7.2+)
        handler: optional callable implementing the tool (Phase 7.3+)
    """
    name: str
    description: str
    category: ToolCategory
    args_model: Optional[type] = None
    handler: Optional[Callable[..., Any]] = None


@dataclass
class ToolCall:
    """A model-requested tool invocation (before authorization/execution)."""
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolErrorInfo:
    """Structured error info attached to a failed ToolResult."""
    code: str
    message: str
    details: Optional[dict[str, Any]] = None


@dataclass
class ToolResult:
    """Outcome of a tool call."""
    tool_name: str
    success: bool
    output: Optional[Any] = None
    error: Optional[ToolErrorInfo] = None
