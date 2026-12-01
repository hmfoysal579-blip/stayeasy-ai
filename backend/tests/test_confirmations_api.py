"""Phase 7.4 — Confirmation workflow tests."""
import json
from datetime import datetime, timedelta
from uuid import uuid4
import pytest

from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.tool_confirmation import ToolConfirmation
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.confirmations.service import (
    create_confirmation,
    list_pending,
    get_confirmation,
    approve_confirmation,
    reject_confirmation,
)
from backend.app.confirmations.exceptions import ConfirmationError
from backend.app.tools.definitions import (
    register_read_tools, register_action_tools,
)
from .conftest import client


@pytest.fixture(autouse=True)
def _reg():
    register_read_tools()
    register_action_tools()
    yield
    from .conftest import TestingSessionLocal
    s = TestingSessionLocal()
    try:
        s.query(ToolConfirmation).delete()
        s.commit()
    finally:
        s.close()


def _h(db, name="H"):
    h = Hotel(name=name, code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _u(db, hid, role="admin"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


def _room(db, hid, num="101"):
    r = Room(hotel_id=hid, room_number=num, room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status="available", is_active=True)
    db.add(r); db.commit(); db.refresh(r); return r


def _token(u):
    return create_access_token(data={"sub": str(u.id)})


def _headers(u):
    return {"Authorization": f"Bearer {_token(u)}"}


class TestCreation:
    def test_create_valid(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        assert conf.id is not None
        assert conf.status == "pending"
        assert conf.user_id == u.id
        assert conf.hotel_id == h.id

    def test_invalid_args_no_record(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        with pytest.raises(ConfirmationError):
            create_confirmation(db_session, u, "room_status_update",
                                 {"room_number": "101", "status": "fake"})
        assert db_session.query(ToolConfirmation).count() == 0

    def test_unknown_tool_no_record(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        with pytest.raises(ConfirmationError):
            create_confirmation(db_session, u, "no_such_tool", {})

    def test_global_user_rejected(self, db_session):
        u = _u(db_session, None, role="admin")
        with pytest.raises(ConfirmationError) as exc:
            create_confirmation(db_session, u, "room_status_update",
                                 {"room_number": "101", "status": "maintenance"})
        assert exc.value.code == "hotel_required"

    def test_unauthorized_role_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id, role="guest")
        with pytest.raises(ConfirmationError) as exc:
            create_confirmation(db_session, u, "room_status_update",
                                 {"room_number": "101", "status": "maintenance"})
        assert exc.value.code == "unauthorized"

    def test_read_tool_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        with pytest.raises(ConfirmationError) as exc:
            create_confirmation(db_session, u, "rooms_list", {})
        assert exc.value.code == "not_action"


class TestApproval:
    def test_approve_executes_handler(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        result = approve_confirmation(db_session, u, conf.id)
        assert result["status"] == "executed"
        db_session.refresh(r)
        assert r.status == "maintenance"
        db_session.refresh(conf)
        assert conf.status == "executed"

    def test_approve_revalidates_permission(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        # Downgrade role — permission revoked
        u.role = "guest"
        db_session.commit()
        with pytest.raises(ConfirmationError) as exc:
            approve_confirmation(db_session, u, conf.id)
        assert exc.value.code == "unauthorized"
        db_session.refresh(r)
        assert r.status == "available"  # unchanged


class TestRejection:
    def test_reject_does_not_execute(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        reject_confirmation(db_session, u, conf.id)
        db_session.refresh(r)
        assert r.status == "available"
        db_session.refresh(conf)
        assert conf.status == "rejected"


class TestExpiration:
    def test_expired_cannot_approve(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        conf.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db_session.commit()
        with pytest.raises(ConfirmationError) as exc:
            approve_confirmation(db_session, u, conf.id)
        assert exc.value.code == "expired"

    def test_expired_not_listed_pending(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        conf.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db_session.commit()
        pending = list_pending(db_session, u)
        assert all(c.id != conf.id for c in pending)


class TestTenantIsolation:
    def test_other_user_cannot_get(self, db_session):
        h = _h(db_session); u1 = _u(db_session, h.id); u2 = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u1, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        with pytest.raises(ConfirmationError) as exc:
            get_confirmation(db_session, u2, conf.id)
        assert exc.value.code == "not_found"

    def test_other_user_cannot_approve(self, db_session):
        h = _h(db_session); u1 = _u(db_session, h.id); u2 = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u1, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        with pytest.raises(ConfirmationError):
            approve_confirmation(db_session, u2, conf.id)

    def test_other_hotel_cannot_access(self, db_session):
        h1 = _h(db_session); h2 = _h(db_session)
        u1 = _u(db_session, h1.id); u2 = _u(db_session, h2.id)
        _room(db_session, h1.id, "101")
        conf = create_confirmation(db_session, u1, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        with pytest.raises(ConfirmationError):
            get_confirmation(db_session, u2, conf.id)


class TestAPIEndpoints:
    def test_list_returns_only_mine(self, db_session):
        h = _h(db_session); u1 = _u(db_session, h.id); u2 = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        create_confirmation(db_session, u1, "room_status_update",
                              {"room_number": "101", "status": "maintenance"})
        r = client.get("/api/confirmations", headers=_headers(u2))
        assert r.status_code == 200
        assert r.json()["count"] == 0

    def test_list_for_me(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        create_confirmation(db_session, u, "room_status_update",
                              {"room_number": "101", "status": "maintenance"})
        r = client.get("/api/confirmations", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        assert body["count"] == 1
        item = body["items"][0]
        assert item["tool_name"] == "room_status_update"
        assert item["is_pending"] is True
        assert "room_number" in str(item["summary"]).lower() or "101" in str(item["summary"])

    def test_get_detail(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        r = client.get(f"/api/confirmations/{conf.id}", headers=_headers(u))
        assert r.status_code == 200
        assert r.json()["id"] == conf.id

    def test_get_cross_user_404(self, db_session):
        h = _h(db_session); u1 = _u(db_session, h.id); u2 = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u1, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        r = client.get(f"/api/confirmations/{conf.id}", headers=_headers(u2))
        assert r.status_code == 404

    def test_approve_via_api(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        resp = client.post(f"/api/confirmations/{conf.id}/approve", headers=_headers(u))
        assert resp.status_code == 200
        assert resp.json()["status"] == "executed"
        db_session.refresh(r)
        assert r.status == "maintenance"

    def test_reject_via_api(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        conf = create_confirmation(db_session, u, "room_status_update",
                                     {"room_number": "101", "status": "maintenance"})
        resp = client.post(f"/api/confirmations/{conf.id}/reject", headers=_headers(u))
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    def test_unauthenticated_401(self):
        r = client.get("/api/confirmations")
        assert r.status_code in (401, 403)
