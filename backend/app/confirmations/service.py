"""Phase 7.4/7.5 — Tool confirmation service with audit logging.

All entry points take an authenticated current_user and derive hotel scope
from current_user.hotel_id. Never trust model-supplied identity.

Phase 7.5: every lifecycle transition (created, approved, rejected, expired,
executed, failed) records a corresponding audit entry in the same database
transaction, so the state transition and its audit record succeed or fail
together (fail-closed on audit failure).
"""
import json
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.database.models.tool_confirmation import ToolConfirmation
from backend.app.database.models.user import User
from backend.app.database.schemas.tool_confirmation import (
    ConfirmationResponse,
    ConfirmationSummary,
)
from backend.app.confirmations.exceptions import ConfirmationError
from backend.app.confirmations.summaries import build_summary
from backend.app.audit.service import record_event
from backend.app.tools.authorizer import authorize
from backend.app.tools.exceptions import (
    ToolAuthorizationError,
    ToolError,
    UnknownToolError,
)
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory
from backend.app.tools.validator import validate_arguments


logger = logging.getLogger(__name__)

CONFIRMATION_TTL_MINUTES = 15
MAX_PENDING_LIST = 50


def _check_hotel_scope(user: User) -> None:
    if user.hotel_id is None:
        raise ConfirmationError("hotel_required",
                                 "Hotel-scoped user required for action confirmations")


def _owned_query(db: Session, user: User, extra_filters=None):
    q = db.query(ToolConfirmation).filter(ToolConfirmation.user_id == user.id)
    if user.hotel_id is None:
        q = q.filter(ToolConfirmation.hotel_id.is_(None))
    else:
        q = q.filter(ToolConfirmation.hotel_id == user.hotel_id)
    if extra_filters is not None:
        for f in extra_filters:
            q = q.filter(f)
    return q


def create_confirmation(db: Session, user: User,
                        tool_name: str, arguments_dict: dict) -> ToolConfirmation:
    _check_hotel_scope(user)
    try:
        definition = tool_registry.lookup(tool_name)
    except UnknownToolError:
        raise ConfirmationError("unknown_tool", f"Unknown tool: {tool_name}") from None
    if definition.category != ToolCategory.ACTION:
        raise ConfirmationError("not_action",
                                 "Only ACTION tools require confirmation")
    try:
        validated = validate_arguments(definition, arguments_dict)
    except ToolError as exc:
        raise ConfirmationError("invalid_arguments", str(exc)) from None
    try:
        authorize(definition, user)
    except ToolAuthorizationError as exc:
        raise ConfirmationError("unauthorized", str(exc)) from None

    summary = build_summary(tool_name, validated)
    conf = ToolConfirmation(
        user_id=user.id,
        hotel_id=user.hotel_id,
        tool_name=tool_name,
        arguments_json=json.dumps(validated.model_dump(), default=str),
        summary_json=json.dumps(summary, default=str),
        status="pending",
        expires_at=datetime.utcnow() + timedelta(minutes=CONFIRMATION_TTL_MINUTES),
    )
    db.add(conf)
    db.flush()  # assign conf.id without committing
    record_event(
        db,
        event_type="confirmation.created",
        actor_user=user,
        hotel_id=user.hotel_id,
        tool_name=tool_name,
        confirmation_id=conf.id,
        outcome="pending",
        metadata={"summary_title": summary.get("title", "")},
    )
    db.commit()
    db.refresh(conf)
    return conf


def _auto_expire(db: Session, user: User) -> None:
    now = datetime.utcnow()
    rows = _owned_query(db, user, [ToolConfirmation.status == "pending",
                                    ToolConfirmation.expires_at.isnot(None),
                                    ToolConfirmation.expires_at < now]
                        ).all()
    if not rows:
        return
    for row in rows:
        row.status = "expired"
        row.decided_at = now
        record_event(
            db,
            event_type="confirmation.expired",
            actor_user=user,
            hotel_id=user.hotel_id,
            tool_name=row.tool_name,
            confirmation_id=row.id,
            outcome="expired",
        )
    db.commit()


def list_pending(db: Session, user: User,
                  limit: int = MAX_PENDING_LIST):
    _auto_expire(db, user)
    return (_owned_query(db, user, [ToolConfirmation.status == "pending"])
            .order_by(ToolConfirmation.created_at.desc())
            .limit(limit)
            .all())


def get_confirmation(db: Session, user: User, confirmation_id: int) -> ToolConfirmation:
    _auto_expire(db, user)
    conf = _owned_query(db, user, [ToolConfirmation.id == confirmation_id]).first()
    if conf is None:
        raise ConfirmationError("not_found", "Confirmation not found")
    return conf


def approve_confirmation(db: Session, user: User, confirmation_id: int) -> dict:
    conf = _owned_query(db, user, [ToolConfirmation.id == confirmation_id]).first()
    if conf is None:
        raise ConfirmationError("not_found", "Confirmation not found")
    if conf.status != "pending":
        raise ConfirmationError("not_pending", f"Confirmation is {conf.status}")

    now = datetime.utcnow()
    if conf.expires_at and conf.expires_at < now:
        rows_exp = _owned_query(db, user,
                      [ToolConfirmation.id == confirmation_id,
                       ToolConfirmation.status == "pending"]
                      ).update({"status": "expired", "decided_at": now},
                               synchronize_session=False)
        if rows_exp > 0:
            record_event(
                db,
                event_type="confirmation.expired",
                actor_user=user,
                hotel_id=user.hotel_id,
                tool_name=conf.tool_name,
                confirmation_id=confirmation_id,
                outcome="expired",
            )
        db.commit()
        raise ConfirmationError("expired", "Confirmation has expired")

    # Atomic: UPDATE + audit in one transaction
    rows = _owned_query(db, user,
                         [ToolConfirmation.id == confirmation_id,
                          ToolConfirmation.status == "pending"]
                         ).update({"status": "executing", "decided_at": now},
                                  synchronize_session=False)
    if rows == 0:
        db.rollback()
        raise ConfirmationError("already_processed",
                                 "Confirmation already processed")
    record_event(
        db,
        event_type="confirmation.approved",
        actor_user=user,
        hotel_id=user.hotel_id,
        tool_name=conf.tool_name,
        confirmation_id=confirmation_id,
        outcome="approved",
    )
    db.commit()

    try:
        definition = tool_registry.lookup(conf.tool_name)
    except UnknownToolError:
        _mark_failed(db, confirmation_id, "unknown_tool", user=user)
        raise ConfirmationError("unknown_tool", "Tool no longer registered") from None

    try:
        stored_args = json.loads(conf.arguments_json)
    except Exception:
        _mark_failed(db, confirmation_id, "corrupt_arguments", user=user)
        raise ConfirmationError("corrupt_arguments", "Stored arguments unusable") from None

    try:
        validated = validate_arguments(definition, stored_args)
    except ToolError as exc:
        _mark_failed(db, confirmation_id, "invalid_arguments", user=user)
        raise ConfirmationError("invalid_arguments",
                                 f"Stored arguments invalid: {exc}") from None

    try:
        authorize(definition, user)
    except ToolAuthorizationError as exc:
        _mark_failed(db, confirmation_id, "unauthorized", user=user)
        raise ConfirmationError("unauthorized", str(exc)) from None

    if definition.handler is None:
        _mark_failed(db, confirmation_id, "no_handler", user=user)
        raise ConfirmationError("no_handler", "Tool has no handler")

    try:
        raw = definition.handler(db=db, current_user=user, **validated.model_dump())
    except Exception as exc:
        logger.warning("Confirmation %s handler failed: %s",
                        confirmation_id, type(exc).__name__)
        _mark_failed(db, confirmation_id, "execution_failed", user=user)
        raise ConfirmationError("execution_failed", "Tool execution failed") from None

    _owned_query(db, user,
                  [ToolConfirmation.id == confirmation_id,
                   ToolConfirmation.status == "executing"]
                  ).update({
        "status": "executed",
        "executed_at": datetime.utcnow(),
        "result_json": json.dumps(raw, default=str),
    }, synchronize_session=False)
    record_event(
        db,
        event_type="confirmation.executed",
        actor_user=user,
        hotel_id=user.hotel_id,
        tool_name=conf.tool_name,
        confirmation_id=confirmation_id,
        outcome="executed",
    )
    db.commit()
    return {"status": "executed", "result": raw}


def reject_confirmation(db: Session, user: User, confirmation_id: int) -> dict:
    conf = _owned_query(db, user, [ToolConfirmation.id == confirmation_id]).first()
    if conf is None:
        raise ConfirmationError("not_found", "Confirmation not found")

    now = datetime.utcnow()
    if conf.status == "pending" and conf.expires_at and conf.expires_at < now:
        rows_exp = _owned_query(db, user,
                      [ToolConfirmation.id == confirmation_id,
                       ToolConfirmation.status == "pending"]
                      ).update({"status": "expired", "decided_at": now},
                               synchronize_session=False)
        if rows_exp > 0:
            record_event(
                db,
                event_type="confirmation.expired",
                actor_user=user,
                hotel_id=user.hotel_id,
                tool_name=conf.tool_name,
                confirmation_id=confirmation_id,
                outcome="expired",
            )
        db.commit()
        raise ConfirmationError("expired", "Confirmation has expired")

    # Atomic: UPDATE + audit in one transaction
    rows = _owned_query(db, user,
                         [ToolConfirmation.id == confirmation_id,
                          ToolConfirmation.status == "pending"]
                         ).update({"status": "rejected", "decided_at": now},
                                  synchronize_session=False)
    if rows == 0:
        db.rollback()
        raise ConfirmationError("already_processed",
                                 "Confirmation already processed")
    record_event(
        db,
        event_type="confirmation.rejected",
        actor_user=user,
        hotel_id=user.hotel_id,
        tool_name=conf.tool_name,
        confirmation_id=confirmation_id,
        outcome="rejected",
    )
    db.commit()
    return {"status": "rejected"}


def _mark_failed(db: Session, confirmation_id: int, reason: str, user=None) -> None:
    try:
        db.query(ToolConfirmation).filter(
            ToolConfirmation.id == confirmation_id,
        ).update({
            "status": "failed",
            "decided_at": datetime.utcnow(),
            "result_json": json.dumps({"error": reason}),
        }, synchronize_session=False)
        if user is not None:
            record_event(
                db,
                event_type="confirmation.failed",
                actor_user=user,
                hotel_id=user.hotel_id,
                confirmation_id=confirmation_id,
                outcome="failed",
                metadata={"error_category": reason},
            )
        db.commit()
    except Exception:
        db.rollback()


def to_public_response(conf: ToolConfirmation) -> ConfirmationResponse:
    now = datetime.utcnow()
    try:
        summary_dict = json.loads(conf.summary_json)
    except Exception:
        summary_dict = {"title": f"Action: {conf.tool_name}", "changes": []}
    is_expired = conf.status == "expired" or (
        conf.status == "pending" and conf.expires_at is not None
        and conf.expires_at < now
    )
    return ConfirmationResponse(
        id=conf.id,
        tool_name=conf.tool_name,
        status=conf.status,
        summary=ConfirmationSummary(**summary_dict),
        created_at=conf.created_at,
        expires_at=conf.expires_at,
        decided_at=conf.decided_at,
        executed_at=conf.executed_at,
        is_expired=is_expired,
        is_pending=(conf.status == "pending" and not is_expired),
    )
