"""Phase 7.5 — Append-only protection + lifecycle integration tests."""
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.tool_confirmation import ToolConfirmation
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.confirmations.service import (
    create_confirmation, approve_confirmation, reject_confirmation,
)
from backend.app.tools.definitions import (
    register_read_tools, register_action_tools,
)
from backend.app.api import api_router


@pytest.fixture(autouse=True)
def _setup(db_session):
    register_read_tools(); register_action_tools()
    yield
    db_session.query(AuditLog).delete()
    db_session.query(ToolConfirmation).delete()
    db_session.commit()


def _mk(db):
    h = Hotel(name="H", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h)
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role="admin", hotel_id=h.id, is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    r = Room(hotel_id=h.id, room_number="101", room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status="available", is_active=True)
    db.add(r); db.commit(); db.refresh(r)
    return h, u, r


class TestNoMutationRoutes:
    def test_no_put_route(self):
        paths_methods = [
            (r.path, m) for r in api_router.routes
            for m in getattr(r, "methods", set()) or set()
        ]
        for path, method in paths_methods:
            if "/audit" in path:
                assert method in ("GET", "HEAD", "OPTIONS"), \
                    f"Unexpected {method} on {path}"

    def test_no_delete_route(self):
        paths_methods = [
            (r.path, m) for r in api_router.routes
            for m in getattr(r, "methods", set()) or set()
        ]
        for path, method in paths_methods:
            if "/audit" in path:
                assert method != "DELETE", f"DELETE route exists on {path}"

    def test_no_patch_route(self):
        paths_methods = [
            (r.path, m) for r in api_router.routes
            for m in getattr(r, "methods", set()) or set()
        ]
        for path, method in paths_methods:
            if "/audit" in path:
                assert method != "PATCH", f"PATCH route exists on {path}"

    def test_service_has_no_update_method(self):
        from backend.app.audit import service as audit_service
        public = [n for n in dir(audit_service) if not n.startswith("_")]
        for name in public:
            assert "update" not in name.lower(), f"Unexpected update method: {name}"
            assert "delete" not in name.lower(), f"Unexpected delete method: {name}"
            assert "remove" not in name.lower(), f"Unexpected remove method: {name}"


class TestLifecycleAudit:
    def test_create_writes_audit(self, db_session):
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        rows = db_session.query(AuditLog).order_by(AuditLog.id).all()
        assert len(rows) == 1
        assert rows[0].event_type == "confirmation.created"
        assert rows[0].confirmation_id == conf.id
        assert rows[0].outcome == "pending"
        assert rows[0].actor_user_id == u.id
        assert rows[0].hotel_id == h.id

    def test_approve_writes_approved_then_executed(self, db_session):
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        approve_confirmation(db_session, u, conf.id)
        rows = db_session.query(AuditLog).order_by(AuditLog.id).all()
        event_types = [r.event_type for r in rows]
        assert "confirmation.created" in event_types
        assert "confirmation.approved" in event_types
        assert "confirmation.executed" in event_types
        # order: created before approved before executed
        idx_created = event_types.index("confirmation.created")
        idx_approved = event_types.index("confirmation.approved")
        idx_executed = event_types.index("confirmation.executed")
        assert idx_created < idx_approved < idx_executed

    def test_reject_writes_rejected_not_executed(self, db_session):
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        reject_confirmation(db_session, u, conf.id)
        events = [r.event_type for r in db_session.query(AuditLog).all()]
        assert "confirmation.rejected" in events
        assert "confirmation.executed" not in events
        assert "confirmation.approved" not in events

    def test_double_approve_no_duplicate_executed(self, db_session):
        from backend.app.confirmations.exceptions import ConfirmationError
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        approve_confirmation(db_session, u, conf.id)
        try:
            approve_confirmation(db_session, u, conf.id)
        except ConfirmationError:
            pass
        events = [r.event_type for r in db_session.query(AuditLog).all()]
        assert events.count("confirmation.executed") == 1

    def test_failed_execution_writes_failed(self, db_session, monkeypatch):
        from backend.app.confirmations.exceptions import ConfirmationError
        from backend.app.tools.registry import tool_registry
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        original = tool_registry.lookup("room_status_update").handler
        def _boom(**kw):
            raise RuntimeError("simulated")
        object.__setattr__(tool_registry.lookup("room_status_update"), "handler", _boom)
        try:
            with pytest.raises(ConfirmationError):
                approve_confirmation(db_session, u, conf.id)
        finally:
            object.__setattr__(tool_registry.lookup("room_status_update"), "handler", original)
        events = [r.event_type for r in db_session.query(AuditLog).all()]
        assert "confirmation.failed" in events
        assert "confirmation.executed" not in events

    def test_expired_on_approve_writes_expired(self, db_session):
        from backend.app.confirmations.exceptions import ConfirmationError
        from datetime import datetime, timedelta
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        conf.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db_session.commit()
        with pytest.raises(ConfirmationError):
            approve_confirmation(db_session, u, conf.id)
        events = [r.event_type for r in db_session.query(AuditLog).all()]
        assert "confirmation.expired" in events
        assert "confirmation.executed" not in events
