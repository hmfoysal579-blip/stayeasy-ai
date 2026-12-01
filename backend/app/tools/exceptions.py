"""Phase 7.1 — Tool architecture exceptions."""


class ToolError(Exception):
    """Base error for all tool-related failures."""


class UnknownToolError(ToolError):
    """Requested tool name is not registered."""


class ToolArgumentError(ToolError):
    """Tool arguments are missing, invalid, or wrong type."""


class ToolAuthorizationError(ToolError):
    """Caller lacks permission to invoke this tool."""


class ToolExecutionError(ToolError):
    """Tool handler raised an error during execution."""


class ToolTimeoutError(ToolError):
    """Tool execution exceeded its configured time limit."""


class ToolLimitError(ToolError):
    """Tool call count or resource limit was exceeded."""
