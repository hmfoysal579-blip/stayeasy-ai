"""Phase 7.5 — Audit event type constants."""


class AuditEventType:
    CONFIRMATION_CREATED = "confirmation.created"
    CONFIRMATION_APPROVED = "confirmation.approved"
    CONFIRMATION_REJECTED = "confirmation.rejected"
    CONFIRMATION_EXPIRED = "confirmation.expired"
    CONFIRMATION_EXECUTED = "confirmation.executed"
    CONFIRMATION_FAILED = "confirmation.failed"

    # Phase 8.1 — Reception
    RECEPTION_CHECKED_IN = "reception.checked_in"
    RECEPTION_CHECKED_OUT = "reception.checked_out"
    RECEPTION_ROOM_ASSIGNED = "reception.room_assigned"

    # Phase 8.2 — Housekeeping
    HOUSEKEEPING_TASK_CREATED = "housekeeping.task_created"
    HOUSEKEEPING_TASK_COMPLETED = "housekeeping.task_completed"
    HOUSEKEEPING_TASK_ASSIGNED = "housekeeping.task_assigned"
