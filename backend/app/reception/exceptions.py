"""Phase 8.1 — Reception exceptions."""


class ReceptionError(Exception):
    """Raised when a reception operation fails safely."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)
