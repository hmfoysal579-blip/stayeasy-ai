"""Phase 7.4 — Exactly-once and concurrency tests."""
from uuid import uuid4
import pytest

from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.tool_confirmation import ToolConfirmation
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.confirmations.service import (
    create_confirmation, approve_confirmation, reject_confirmation,
)
from backend.app.confirmations.exceptions import ConfirmationError
from backend.app.tools.definitions import (
    register_read_tools, register_action_tools,
)


@pytest.fixture(autouse=True)
def _reg():
    register_read_tools(); register_action_tools()
    yield
    from .conftest import TestingSessionLocal
    s = TestingSessionLocal()
    try:
        s.query(ToolConfirmation).delete(); s.commit()
    finally:
        s.close()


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


class TestExactlyOnce:
    def test_double_approve_second_raises(self, db_session):
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        approve_confirmation(db_session, u, conf.id)
        with pytest.raises(ConfirmationError) as exc:
            approve_confirmation(db_session, u, conf.id)
        assert exc.value.code in ("not_pending", "already_processed")

    def test_approve_after_reject_rejected(self, db_session):
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        reject_confirmation(db_session, u, conf.id)
        with pytest.raises(ConfirmationError) as exc:
            approve_confirmation(db_session, u, conf.id)
        assert exc.value.code == "not_pending"

    def test_double_reject_second_raises(self, db_session):
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        reject_confirmation(db_session, u, conf.id)
        with pytest.raises(ConfirmationError) as exc:
            reject_confirmation(db_session, u, conf.id)
        assert exc.value.code in ("not_pending", "already_processed")

    def test_failed_execution_marks_failed(self, db_session, monkeypatch):
        """Simulate handler failure; confirmation must end in failed, not executed."""
        h, u, _ = _mk(db_session)
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        # Monkeypatch handler to raise
        from backend.app.tools.registry import tool_registry
        original = tool_registry.lookup("room_status_update").handler
        def _boom(**kw):
            raise RuntimeError("simulated failure")
        object.__setattr__(tool_registry.lookup("room_status_update"), "handler", _boom)
        try:
            with pytest.raises(ConfirmationError) as exc:
                approve_confirmation(db_session, u, conf.id)
            assert exc.value.code == "execution_failed"
            db_session.refresh(conf)
            assert conf.status == "failed"
        finally:
            object.__setattr__(tool_registry.lookup("room_status_update"), "handler", original)
