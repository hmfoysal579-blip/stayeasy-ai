"""Phase 7.1 — In-memory tool registry.

Thread-safe registry of ToolDefinition objects with a single empty
production singleton. No tools are registered in this phase.
"""
import re
import threading

from backend.app.tools.types import ToolDefinition
from backend.app.tools.exceptions import ToolError, UnknownToolError


TOOL_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


class ToolRegistry:
    """Thread-safe registry of tool definitions.

    Enforces snake_case names via TOOL_NAME_PATTERN, uniqueness of names,
    and valid ToolDefinition instances.
    """

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self._lock = threading.RLock()

    def register(self, definition: ToolDefinition) -> None:
        """Register a tool definition.

        Raises ToolError if the definition is invalid or the name is
        already taken.
        """
        if not isinstance(definition, ToolDefinition):
            raise ToolError(
                f"register() expects ToolDefinition, got {type(definition).__name__}"
            )
        name = definition.name
        if not isinstance(name, str) or not TOOL_NAME_PATTERN.match(name):
            raise ToolError(
                f"Invalid tool name: {name!r}. "
                "Names must be snake_case matching ^[a-z][a-z0-9_]{1,63}$."
            )
        with self._lock:
            if name in self._tools:
                raise ToolError(f"Tool {name!r} is already registered.")
            self._tools[name] = definition

    def lookup(self, name: str) -> ToolDefinition:
        """Return the ToolDefinition registered under `name`.

        Raises UnknownToolError if not registered.
        """
        with self._lock:
            try:
                return self._tools[name]
            except KeyError:
                raise UnknownToolError(f"Tool {name!r} is not registered.") from None

    def all(self) -> list[ToolDefinition]:
        """Return all registered definitions in registration order."""
        with self._lock:
            return list(self._tools.values())


tool_registry = ToolRegistry()
