"""Phase 8.3 — Maintenance exceptions."""
class MaintenanceError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)
