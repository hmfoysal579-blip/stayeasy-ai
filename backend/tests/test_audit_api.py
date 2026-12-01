"""Phase 7.5 — Audit API tests."""
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.audit.service import record_event
from .conftest import client


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.commit()


def _h(db, name="H"):
    h = Hotel(name=name, code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _u(db, hid, role="admin"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


def _headers(u):
    tok = create_access_token(data={"sub": str(u.id)})
    return {"Authorization": f"Bearer {tok}"}


def _seed_events(db, h, u, n=3):
    for i in range(n):
        record_event(
            db, event_type="confirmation.created",
            actor_user=u, hotel_id=h.id,
            tool_name="room_status_update",
            confirmation_id=100 + i,
            outcome="pending",
        )
    db.commit()


class TestListEndpoint:
    def test_admin_can_list(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _seed_events(db_session, h, u, 3)
        r = client.get("/api/audit", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        assert body["count"] == 3
        assert len(body["items"]) == 3

    def test_manager_can_list(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id, role="manager")
        _seed_events(db_session, h, u, 2)
        r = client.get("/api/audit", headers=_headers(u))
        assert r.status_code == 200
        assert r.json()["count"] == 2

    def test_reception_denied(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id, role="reception")
        r = client.get("/api/audit", headers=_headers(u))
        assert r.status_code == 403

    def test_guest_denied(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id, role="guest")
        r = client.get("/api/audit", headers=_headers(u))
        assert r.status_code == 403

    def test_global_admin_denied(self, db_session):
        u = _u(db_session, None, role="admin")
        r = client.get("/api/audit", headers=_headers(u))
        assert r.status_code == 403

    def test_unauthenticated_denied(self):
        r = client.get("/api/audit")
        assert r.status_code in (401, 403)

    def test_hotel_isolation(self, db_session):
        h1 = _h(db_session, "H1"); h2 = _h(db_session, "H2")
        u1 = _u(db_session, h1.id); u2 = _u(db_session, h2.id)
        _seed_events(db_session, h1, u1, 2)
        _seed_events(db_session, h2, u2, 3)
        r1 = client.get("/api/audit", headers=_headers(u1))
        r2 = client.get("/api/audit", headers=_headers(u2))
        assert r1.json()["count"] == 2
        assert r2.json()["count"] == 3


class TestFilters:
    def test_event_type_filter(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u, hotel_id=h.id, confirmation_id=1)
        record_event(db_session, event_type="confirmation.approved",
                     actor_user=u, hotel_id=h.id, confirmation_id=1)
        db_session.commit()
        r = client.get("/api/audit?event_type=confirmation.created", headers=_headers(u))
        assert r.json()["count"] == 1
        assert r.json()["items"][0]["event_type"] == "confirmation.created"

    def test_confirmation_id_filter(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u, hotel_id=h.id, confirmation_id=1)
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u, hotel_id=h.id, confirmation_id=2)
        db_session.commit()
        r = client.get("/api/audit?confirmation_id=1", headers=_headers(u))
        assert r.json()["count"] == 1
        assert r.json()["items"][0]["confirmation_id"] == 1


class TestPagination:
    def test_limit_and_offset(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _seed_events(db_session, h, u, 10)
        r = client.get("/api/audit?limit=3&offset=0", headers=_headers(u))
        assert r.json()["count"] == 10
        assert len(r.json()["items"]) == 3

        r2 = client.get("/api/audit?limit=3&offset=6", headers=_headers(u))
        assert r2.json()["count"] == 10
        assert len(r2.json()["items"]) == 3

    def test_limit_over_max_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = client.get("/api/audit?limit=1000", headers=_headers(u))
        assert r.status_code == 422  # FastAPI validation rejects


class TestDetail:
    def test_get_single_event(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u, hotel_id=h.id, confirmation_id=77)
        db_session.commit()
        row = db_session.query(AuditLog).first()
        r = client.get(f"/api/audit/{row.id}", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        assert body["id"] == row.id
        assert body["event_type"] == "confirmation.created"
        assert body["confirmation_id"] == 77

    def test_cross_hotel_detail_404(self, db_session):
        h1 = _h(db_session); h2 = _h(db_session)
        u1 = _u(db_session, h1.id); u2 = _u(db_session, h2.id)
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u1, hotel_id=h1.id)
        db_session.commit()
        row = db_session.query(AuditLog).first()
        r = client.get(f"/api/audit/{row.id}", headers=_headers(u2))
        assert r.status_code == 404
