"""Step 3.5 — Housekeeping API tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hotel(headers, code, name):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_room(headers, hotel_id, room_number):
    r = client.post(
        "/api/rooms",
        json={
            "hotel_id": hotel_id,
            "room_number": room_number,
            "room_type": "Standard",
            "capacity": 2,
            "base_price": 100.00,
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_task(headers, hotel_id, room_id, **overrides):
    payload = {"hotel_id": hotel_id, "room_id": room_id}
    payload.update(overrides)
    r = client.post("/api/housekeeping", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _headers_for(user):
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _make_scoped_user(db_session, username, role, hotel_id):
    u = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password("password123"),
        full_name=username,
        role=role,
        hotel_id=hotel_id,
        is_active=True,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


@pytest.fixture
def maintenance_user(db_session):
    u = User(
        username="hk_maint", email="hk_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="HK Maint", role="maintenance", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def restaurant_user(db_session):
    u = User(
        username="hk_rest", email="hk_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="HK Rest", role="restaurant", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def headers_maintenance(maintenance_user):
    return _headers_for(maintenance_user)


@pytest.fixture
def headers_restaurant(restaurant_user):
    return _headers_for(restaurant_user)


# ===========================================================================
# 1-4. Authentication
# ===========================================================================

class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/housekeeping", json={"hotel_id": 1, "room_id": 1})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        assert client.get("/api/housekeeping").status_code == 401

    def test_get_unauthenticated_401(self):
        assert client.get("/api/housekeeping/1").status_code == 401

    def test_update_unauthenticated_401(self):
        assert client.put("/api/housekeeping/1", json={"status": "completed"}).status_code == 401


# ===========================================================================
# 5-8. Permission denials on create
# ===========================================================================

class TestCreateDenied:
    def test_reception_cannot_create_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "HD1", "Hotel HD1")
        rid = _make_room(headers_admin, hid, "HD1-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_reception,
        )
        assert r.status_code == 403

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, "HD2", "Hotel HD2")
        rid = _make_room(headers_admin, hid, "HD2-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_maintenance,
        )
        assert r.status_code == 403

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant):
        hid = _make_hotel(headers_admin, "HD3", "Hotel HD3")
        rid = _make_room(headers_admin, hid, "HD3-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_restaurant,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest):
        hid = _make_hotel(headers_admin, "HD4", "Hotel HD4")
        rid = _make_room(headers_admin, hid, "HD4-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_guest,
        )
        assert r.status_code == 403


# ===========================================================================
# 9-11. Permission grants on create
# ===========================================================================

class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "HG1", "Hotel HG1")
        rid = _make_room(headers_admin, hid, "HG1-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["status"] == "pending"
        assert r.json()["room_number"] == "HG1-1"

    def test_manager_can_create_201(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "HG2", "Hotel HG2")
        rid = _make_room(headers_admin, hid, "HG2-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_housekeeping_can_create_201(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "HG3", "Hotel HG3")
        rid = _make_room(headers_admin, hid, "HG3-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_housekeeping,
        )
        assert r.status_code == 201


# ===========================================================================
# 12-14. Permission denials on view
# ===========================================================================

class TestViewDenied:
    def test_reception_cannot_view_403(self, headers_reception):
        assert client.get("/api/housekeeping", headers=headers_reception).status_code == 403

    def test_maintenance_cannot_view_403(self, headers_maintenance):
        assert client.get("/api/housekeeping", headers=headers_maintenance).status_code == 403

    def test_restaurant_cannot_view_403(self, headers_restaurant):
        assert client.get("/api/housekeeping", headers=headers_restaurant).status_code == 403


# ===========================================================================
# 15-19. Create validation
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": 999999, "room_id": 1},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_room_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "HV1", "Hotel HV1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": 999999},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_room_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "HV2", "Hotel HV2")
        h2 = _make_hotel(headers_admin, "HV3", "Hotel HV3")
        rid = _make_room(headers_admin, h2, "HV3-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": h1, "room_id": rid},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_invalid_status_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "HV4", "Hotel HV4")
        rid = _make_room(headers_admin, hid, "HV4-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid, "status": "bogus"},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_invalid_priority_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "HV5", "Hotel HV5")
        rid = _make_room(headers_admin, hid, "HV5-1")
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": hid, "room_id": rid, "priority": "impossible"},
            headers=headers_admin,
        )
        assert r.status_code == 422


# ===========================================================================
# 20-23. Read
# ===========================================================================

class TestRead:
    def test_admin_lists_all(self, headers_admin):
        h1 = _make_hotel(headers_admin, "HR1", "Hotel HR1")
        h2 = _make_hotel(headers_admin, "HR2", "Hotel HR2")
        r1 = _make_room(headers_admin, h1, "HR1-1")
        r2 = _make_room(headers_admin, h2, "HR2-1")
        _make_task(headers_admin, h1, r1)
        _make_task(headers_admin, h2, r2)
        r = client.get("/api/housekeeping", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {t["hotel_id"] for t in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_lists_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "HR3", "Hotel HR3")
        h2 = _make_hotel(headers_admin, "HR4", "Hotel HR4")
        r1 = _make_room(headers_admin, h1, "HR3-1")
        r2 = _make_room(headers_admin, h2, "HR4-1")
        _make_task(headers_admin, h1, r1)
        _make_task(headers_admin, h2, r2)
        hk = _make_scoped_user(db_session, "hr_hk", "housekeeping", h1)
        hh = _headers_for(hk)
        r = client.get("/api/housekeeping", headers=hh)
        assert r.status_code == 200
        assert all(t["hotel_id"] == h1 for t in r.json())

    def test_get_missing_404(self, headers_admin):
        assert client.get("/api/housekeeping/999999", headers=headers_admin).status_code == 404

    def test_filter_by_status(self, headers_admin):
        hid = _make_hotel(headers_admin, "HR5", "Hotel HR5")
        rid = _make_room(headers_admin, hid, "HR5-1")
        _make_task(headers_admin, hid, rid, status="pending")
        _make_task(headers_admin, hid, rid, status="in_progress")
        r = client.get("/api/housekeeping?status=in_progress", headers=headers_admin)
        assert r.status_code == 200
        rows = r.json()
        assert all(t["status"] == "in_progress" for t in rows)
        assert len(rows) >= 1


# ===========================================================================
# 24-27. Update
# ===========================================================================

class TestUpdate:
    def test_admin_updates_status_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "HU1", "Hotel HU1")
        rid = _make_room(headers_admin, hid, "HU1-1")
        task = _make_task(headers_admin, hid, rid)
        r = client.put(
            f"/api/housekeeping/{task['id']}",
            json={"status": "in_progress"},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["status"] == "in_progress"

    def test_housekeeping_updates_200(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "HU2", "Hotel HU2")
        rid = _make_room(headers_admin, hid, "HU2-1")
        task = _make_task(headers_admin, hid, rid)
        r = client.put(
            f"/api/housekeeping/{task['id']}",
            json={"status": "completed"},
            headers=headers_housekeeping,
        )
        assert r.status_code == 200

    def test_reception_cannot_update_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "HU3", "Hotel HU3")
        rid = _make_room(headers_admin, hid, "HU3-1")
        task = _make_task(headers_admin, hid, rid)
        r = client.put(
            f"/api/housekeeping/{task['id']}",
            json={"status": "completed"},
            headers=headers_reception,
        )
        assert r.status_code == 403

    def test_update_missing_404(self, headers_admin):
        assert client.put(
            "/api/housekeeping/999999", json={"status": "completed"}, headers=headers_admin
        ).status_code == 404


# ===========================================================================
# 28-31. Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "HI1", "Hotel HI1")
        h2 = _make_hotel(headers_admin, "HI2", "Hotel HI2")
        r2 = _make_room(headers_admin, h2, "HI2-1")
        foreign = _make_task(headers_admin, h2, r2)
        hk = _make_scoped_user(db_session, "hi_hk", "housekeeping", h1)
        hh = _headers_for(hk)
        r = client.get(f"/api/housekeeping/{foreign['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "HI3", "Hotel HI3")
        h2 = _make_hotel(headers_admin, "HI4", "Hotel HI4")
        r2 = _make_room(headers_admin, h2, "HI4-1")
        foreign = _make_task(headers_admin, h2, r2)
        hk = _make_scoped_user(db_session, "hi_hk2", "housekeeping", h1)
        hh = _headers_for(hk)
        r = client.put(
            f"/api/housekeeping/{foreign['id']}",
            json={"status": "completed"},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_create_for_foreign_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "HI5", "Hotel HI5")
        h2 = _make_hotel(headers_admin, "HI6", "Hotel HI6")
        r2 = _make_room(headers_admin, h2, "HI6-1")
        hk = _make_scoped_user(db_session, "hi_hk3", "housekeeping", h1)
        hh = _headers_for(hk)
        r = client.post(
            "/api/housekeeping",
            json={"hotel_id": h2, "room_id": r2},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_query_param_ignored(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "HI7", "Hotel HI7")
        h2 = _make_hotel(headers_admin, "HI8", "Hotel HI8")
        r1 = _make_room(headers_admin, h1, "HI7-1")
        r2 = _make_room(headers_admin, h2, "HI8-1")
        _make_task(headers_admin, h1, r1)
        _make_task(headers_admin, h2, r2)
        hk = _make_scoped_user(db_session, "hi_hk4", "housekeeping", h1)
        hh = _headers_for(hk)
        r = client.get(f"/api/housekeeping?hotel_id={h2}", headers=hh)
        assert r.status_code == 200
        assert all(t["hotel_id"] == h1 for t in r.json())


# ===========================================================================
# 32-33. Response safety
# ===========================================================================

class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "HS1", "Hotel HS1")
        rid = _make_room(headers_admin, hid, "HS1-1")
        task = _make_task(headers_admin, hid, rid)
        for f in (
            "id", "hotel_id", "room_id", "room_number", "assigned_user_id",
            "status", "priority", "notes", "created_at", "updated_at",
        ):
            assert f in task, f"missing field: {f}"

    def test_response_no_unexpected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "HS2", "Hotel HS2")
        rid = _make_room(headers_admin, hid, "HS2-1")
        task = _make_task(headers_admin, hid, rid)
        for bad in ("password", "hashed_password", "token", "secret", "room", "hotel", "user"):
            assert bad not in task