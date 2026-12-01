"""Phase 8.2 — Housekeeping exceptions."""


class HousekeepingError(Exception):
    """Raised when a housekeeping operation fails safely."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)
