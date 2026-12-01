"""Phase 9.3 — Notification role-targeting tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from backend.app.database.models.user import User
from backend.app.database.models.notification import Notification
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


def _mk_user(db, role, hotel_id, suffix):
    u = User(
        username=f"nt_{suffix}", email=f"nt_{suffix}@test.com",
        hashed_password=hash_password("password123"), full_name=suffix,
        role=role, hotel_id=hotel_id, is_active=True,
    )
    db.add(u); db.commit(); db.refresh(u); return u


def _mk_hotel_via_api(headers_admin, code):
    r = client.post("/api/hotels", json={"name": f"H-{code}", "code": code}, headers=headers_admin)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _headers(user):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


def _mk_hotel_user(db, hotel_id, role, suffix):
    return _mk_user(db, role, hotel_id, suffix)


class TestBroadcastEndpoint:
    @pytest.fixture
    def setup(self, db_session, headers_admin):
        hotel_id = _mk_hotel_via_api(headers_admin, f"BRD-{pytest.__dict__.get('_ctr', 1)}")
        pytest._ctr = pytest.__dict__.get('_ctr', 1) + 1
        hk = _mk_hotel_user(db_session, hotel_id, "housekeeping", f"hk_{hotel_id}")
        admin = _mk_hotel_user(db_session, hotel_id, "admin", f"adm_{hotel_id}")
        return hotel_id, hk, admin

    def test_broadcast_creates_role_targeted(self, db_session, headers_admin, setup):
        hotel_id, hk, admin = setup
        r = client.post("/api/notifications/broadcast", headers=headers_admin, json={
            "hotel_id": hotel_id,
            "role": "housekeeping",
            "title": "Breakfast setup",
            "body": "Please prepare breakfast by 7am",
            "category": "housekeeping",
            "priority": "high",
        })
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["role"] == "housekeeping"
        assert body["priority"] == "high"

    def test_role_targeted_visible_to_correct_role(self, db_session, headers_admin, setup):
        hotel_id, hk, admin = setup
        client.post("/api/notifications/broadcast", headers=headers_admin, json={
            "hotel_id": hotel_id,
            "role": "housekeeping",
            "title": "T1",
            "body": "B1",
        })
        # housekeeping sees it
        r_hk = client.get("/api/notifications", headers=_headers(hk))
        assert r_hk.status_code == 200
        assert len(r_hk.json()) >= 1
        assert any(n["title"] == "T1" for n in r_hk.json())
        # admin does NOT see it (unless also housekeeping)
        r_admin = client.get("/api/notifications", headers=_headers(admin))
        titles = [n["title"] for n in r_admin.json()]
        assert "T1" not in titles

    def test_broadcast_invalid_role_422(self, db_session, headers_admin, setup):
        hotel_id, hk, admin = setup
        r = client.post("/api/notifications/broadcast", headers=headers_admin, json={
            "hotel_id": hotel_id, "role": "fake_role",
            "title": "T", "body": "B",
        })
        assert r.status_code == 422

    def test_priority_validation(self, db_session, headers_admin, setup):
        hotel_id, hk, admin = setup
        r = client.post("/api/notifications/broadcast", headers=headers_admin, json={
            "hotel_id": hotel_id, "role": "admin",
            "title": "T", "body": "B", "priority": "invalid",
        })
        assert r.status_code == 422

    def test_broadcast_requires_auth(self, setup):
        hotel_id, _, _ = setup
        r = client.post("/api/notifications/broadcast", json={
            "hotel_id": hotel_id, "role": "admin", "title": "T", "body": "B",
        })
        assert r.status_code in (401, 403)


class TestUnreadCountPhase93:
    def test_unread_count_endpoint(self, db_session, headers_admin):
        r = client.get("/api/notifications/unread-count", headers=headers_admin)
        assert r.status_code == 200
        assert "count" in r.json()

    def test_unread_count_unauth(self):
        r = client.get("/api/notifications/unread-count")
        assert r.status_code in (401, 403)


class TestMarkAllRead:
    def test_mark_all_read(self, db_session, headers_admin):
        r = client.put("/api/notifications/read-all", headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_mark_all_read_unauth(self):
        r = client.put("/api/notifications/read-all")
        assert r.status_code in (401, 403)
