"""Phase 7.4 — Confirmation exceptions."""


class ConfirmationError(Exception):
    """Raised when a confirmation operation fails safely."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)
