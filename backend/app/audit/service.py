"""Phase 7.5 — Append-only audit service.

record_event() builds an AuditLog row and adds it to the caller's session.
It does NOT commit — the caller controls commit timing so state transitions
and their audit records succeed or fail together.

No update or delete API exists. No method mutates an existing audit record.
Actor and hotel are always taken from the authenticated user object.
Never trust model-supplied identity.
"""
import json
import logging
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.user import User


logger = logging.getLogger(__name__)

MAX_METADATA_BYTES = 2000

ALLOWED_EVENTS = {
    "confirmation.created",
    "confirmation.approved",
    "confirmation.rejected",
    "confirmation.expired",
    "confirmation.executed",
    "confirmation.failed",
    "reception.checked_in",
    "reception.checked_out",
    "reception.room_assigned",
    "housekeeping.task_created",
    "housekeeping.task_completed",
    "housekeeping.task_assigned",
}

ALLOWED_OUTCOMES = {
    "pending", "approved", "rejected", "expired",
    "executed", "failed", "denied", "success",
}

ALLOWED_METADATA_KEYS = {
    "summary_title",
    "reason",
    "previous_status",
    "new_status",
    "priority",
    "room_number",
    "task_id",
    "resource_type",
    "resource_ref",
    "outcome_detail",
    "error_category",
}


def _sanitize_metadata(metadata):
    if not metadata:
        return None
    try:
        filtered = {k: v for k, v in metadata.items() if k in ALLOWED_METADATA_KEYS}
        clean = {}
        for k, v in filtered.items():
            if isinstance(v, (str, int, float, bool)) or v is None:
                clean[k] = v
            else:
                clean[k] = str(v)[:200]
        text = json.dumps(clean, default=str)
        if len(text.encode("utf-8")) > MAX_METADATA_BYTES:
            text = text[:MAX_METADATA_BYTES]
        return text
    except Exception:
        return None


def record_event(
    db: Session,
    *,
    event_type: str,
    actor_user,
    hotel_id,
    tool_name=None,
    resource_type=None,
    resource_ref=None,
    confirmation_id=None,
    outcome=None,
    metadata=None,
):
    """Build and add an AuditLog to the session. Does NOT commit.
    Returns the AuditLog object or None on invalid input (safe, non-fatal).
    """
    try:
        if event_type not in ALLOWED_EVENTS:
            logger.warning("audit: rejected unknown event_type=%r", event_type)
            return None
        if outcome is not None and outcome not in ALLOWED_OUTCOMES:
            logger.warning("audit: rejected unknown outcome=%r", outcome)
            outcome = None

        actor_id = actor_user.id if actor_user is not None else None

        entry = AuditLog(
            hotel_id=hotel_id,
            actor_user_id=actor_id,
            event_type=event_type,
            tool_name=(tool_name or None) and str(tool_name)[:64],
            resource_type=(resource_type or None) and str(resource_type)[:64],
            resource_ref=(resource_ref or None) and str(resource_ref)[:255],
            confirmation_id=confirmation_id,
            outcome=outcome,
            metadata_json=_sanitize_metadata(metadata),
        )
        db.add(entry)
        return entry
    except Exception as exc:
        logger.warning("audit: record_event failed (%s)", type(exc).__name__)
        return None
