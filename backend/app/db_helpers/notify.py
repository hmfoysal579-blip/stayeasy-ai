"""Phase 9.3 — Queue role-targeted notifications from within a caller's transaction.

Callers use:
    queue_role_notification(db, hotel_id, "maintenance", "title", "body", "maintenance", "high")
    db.commit()  # existing — commits notification + main op atomically

If the caller rolls back, the notification rolls back too.
Silent on invalid input — never fails the main operation.
"""
from backend.app.database.models.notification import Notification

VALID_ROLES = {"admin", "manager", "reception", "housekeeping", "maintenance", "restaurant", "guest"}
VALID_CATEGORIES = {
    "general", "system", "reservation", "reception", "housekeeping",
    "maintenance", "restaurant", "guest_experience", "management",
}
VALID_PRIORITIES = {"low", "normal", "high", "urgent"}


def queue_role_notification(
    db, hotel_id, role, title, body,
    category="general", priority="normal", link=None,
):
    """Add a role-targeted notification to the session. Does NOT commit."""
    try:
        if not hotel_id or not role or role not in VALID_ROLES:
            return None
        if category not in VALID_CATEGORIES:
            category = "general"
        if priority not in VALID_PRIORITIES:
            priority = "normal"
        notif = Notification(
            hotel_id=hotel_id,
            recipient_user_id=None,
            role=role,
            title=(title or "")[:200],
            body=(body or "")[:2000],
            category=category,
            priority=priority,
            link=(link or "")[:255] or None,
            is_read=False,
        )
        db.add(notif)
        return notif
    except Exception:
        return None
