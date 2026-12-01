"""Step 3.5 — Increment 2 — Maintenance API tests."""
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
    r = client.post("/api/maintenance", json=payload, headers=headers)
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
        username="mt_maint", email="mt_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="MT Maint", role="maintenance", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def restaurant_user(db_session):
    u = User(
        username="mt_rest", email="mt_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="MT Rest", role="restaurant", is_active=True,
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
        r = client.post("/api/maintenance", json={"hotel_id": 1, "room_id": 1})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        assert client.get("/api/maintenance").status_code == 401

    def test_get_unauthenticated_401(self):
        assert client.get("/api/maintenance/1").status_code == 401

    def test_update_unauthenticated_401(self):
        assert client.put("/api/maintenance/1", json={"status": "completed"}).status_code == 401


# ===========================================================================
# 5-8. Create permission denials
# (housekeeping CANNOT create maintenance tasks — no maintenance.* perms)
# ===========================================================================

class TestCreateDenied:
    def test_reception_cannot_create_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "MD1", "Hotel MD1")
        rid = _make_room(headers_admin, hid, "MD1-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_reception,
        )
        assert r.status_code == 403

    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "MD2", "Hotel MD2")
        rid = _make_room(headers_admin, hid, "MD2-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant):
        hid = _make_hotel(headers_admin, "MD3", "Hotel MD3")
        rid = _make_room(headers_admin, hid, "MD3-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_restaurant,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest):
        hid = _make_hotel(headers_admin, "MD4", "Hotel MD4")
        rid = _make_room(headers_admin, hid, "MD4-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_guest,
        )
        assert r.status_code == 403


# ===========================================================================
# 9-11. Create grants
# ===========================================================================

class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "MG1", "Hotel MG1")
        rid = _make_room(headers_admin, hid, "MG1-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["status"] == "pending"
        assert r.json()["room_number"] == "MG1-1"

    def test_manager_can_create_201(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "MG2", "Hotel MG2")
        rid = _make_room(headers_admin, hid, "MG2-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_maintenance_can_create_201(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, "MG3", "Hotel MG3")
        rid = _make_room(headers_admin, hid, "MG3-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid},
            headers=headers_maintenance,
        )
        assert r.status_code == 201


# ===========================================================================
# 12-15. View denials
# ===========================================================================

class TestViewDenied:
    def test_reception_cannot_view_403(self, headers_reception):
        assert client.get("/api/maintenance", headers=headers_reception).status_code == 403

    def test_housekeeping_cannot_view_403(self, headers_housekeeping):
        assert client.get("/api/maintenance", headers=headers_housekeeping).status_code == 403

    def test_restaurant_cannot_view_403(self, headers_restaurant):
        assert client.get("/api/maintenance", headers=headers_restaurant).status_code == 403

    def test_guest_role_cannot_view_403(self, headers_guest):
        assert client.get("/api/maintenance", headers=headers_guest).status_code == 403


# ===========================================================================
# 16-20. Create validation
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": 999999, "room_id": 1},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_room_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "MV1", "Hotel MV1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": 999999},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_room_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "MV2", "Hotel MV2")
        h2 = _make_hotel(headers_admin, "MV3", "Hotel MV3")
        rid = _make_room(headers_admin, h2, "MV3-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": h1, "room_id": rid},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_invalid_status_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "MV4", "Hotel MV4")
        rid = _make_room(headers_admin, hid, "MV4-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid, "status": "bogus"},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_invalid_priority_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "MV5", "Hotel MV5")
        rid = _make_room(headers_admin, hid, "MV5-1")
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": hid, "room_id": rid, "priority": "impossible"},
            headers=headers_admin,
        )
        assert r.status_code == 422


# ===========================================================================
# 21-24. Read
# ===========================================================================

class TestRead:
    def test_admin_lists_all(self, headers_admin):
        h1 = _make_hotel(headers_admin, "MR1", "Hotel MR1")
        h2 = _make_hotel(headers_admin, "MR2", "Hotel MR2")
        r1 = _make_room(headers_admin, h1, "MR1-1")
        r2 = _make_room(headers_admin, h2, "MR2-1")
        _make_task(headers_admin, h1, r1)
        _make_task(headers_admin, h2, r2)
        r = client.get("/api/maintenance", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {t["hotel_id"] for t in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_lists_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "MR3", "Hotel MR3")
        h2 = _make_hotel(headers_admin, "MR4", "Hotel MR4")
        r1 = _make_room(headers_admin, h1, "MR3-1")
        r2 = _make_room(headers_admin, h2, "MR4-1")
        _make_task(headers_admin, h1, r1)
        _make_task(headers_admin, h2, r2)
        mt = _make_scoped_user(db_session, "mr_mt", "maintenance", h1)
        hh = _headers_for(mt)
        r = client.get("/api/maintenance", headers=hh)
        assert r.status_code == 200
        assert all(t["hotel_id"] == h1 for t in r.json())

    def test_get_missing_404(self, headers_admin):
        assert client.get("/api/maintenance/999999", headers=headers_admin).status_code == 404

    def test_filter_by_status(self, headers_admin):
        hid = _make_hotel(headers_admin, "MR5", "Hotel MR5")
        rid = _make_room(headers_admin, hid, "MR5-1")
        _make_task(headers_admin, hid, rid, status="pending")
        _make_task(headers_admin, hid, rid, status="in_progress")
        r = client.get("/api/maintenance?status=in_progress", headers=headers_admin)
        assert r.status_code == 200
        rows = r.json()
        assert all(t["status"] == "in_progress" for t in rows)
        assert len(rows) >= 1


# ===========================================================================
# 25-28. Update
# ===========================================================================

class TestUpdate:
    def test_admin_updates_status_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "MU1", "Hotel MU1")
        rid = _make_room(headers_admin, hid, "MU1-1")
        task = _make_task(headers_admin, hid, rid)
        r = client.put(
            f"/api/maintenance/{task['id']}",
            json={"status": "in_progress"},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["status"] == "in_progress"

    def test_maintenance_updates_200(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, "MU2", "Hotel MU2")
        rid = _make_room(headers_admin, hid, "MU2-1")
        task = _make_task(headers_admin, hid, rid)
        r = client.put(
            f"/api/maintenance/{task['id']}",
            json={"status": "completed"},
            headers=headers_maintenance,
        )
        assert r.status_code == 200

    def test_reception_cannot_update_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "MU3", "Hotel MU3")
        rid = _make_room(headers_admin, hid, "MU3-1")
        task = _make_task(headers_admin, hid, rid)
        r = client.put(
            f"/api/maintenance/{task['id']}",
            json={"status": "completed"},
            headers=headers_reception,
        )
        assert r.status_code == 403

    def test_update_missing_404(self, headers_admin):
        assert client.put(
            "/api/maintenance/999999", json={"status": "completed"}, headers=headers_admin
        ).status_code == 404


# ===========================================================================
# 29-32. Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "MI1", "Hotel MI1")
        h2 = _make_hotel(headers_admin, "MI2", "Hotel MI2")
        r2 = _make_room(headers_admin, h2, "MI2-1")
        foreign = _make_task(headers_admin, h2, r2)
        mt = _make_scoped_user(db_session, "mi_mt", "maintenance", h1)
        hh = _headers_for(mt)
        r = client.get(f"/api/maintenance/{foreign['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "MI3", "Hotel MI3")
        h2 = _make_hotel(headers_admin, "MI4", "Hotel MI4")
        r2 = _make_room(headers_admin, h2, "MI4-1")
        foreign = _make_task(headers_admin, h2, r2)
        mt = _make_scoped_user(db_session, "mi_mt2", "maintenance", h1)
        hh = _headers_for(mt)
        r = client.put(
            f"/api/maintenance/{foreign['id']}",
            json={"status": "completed"},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_create_for_foreign_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "MI5", "Hotel MI5")
        h2 = _make_hotel(headers_admin, "MI6", "Hotel MI6")
        r2 = _make_room(headers_admin, h2, "MI6-1")
        mt = _make_scoped_user(db_session, "mi_mt3", "maintenance", h1)
        hh = _headers_for(mt)
        r = client.post(
            "/api/maintenance",
            json={"hotel_id": h2, "room_id": r2},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_query_param_ignored(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "MI7", "Hotel MI7")
        h2 = _make_hotel(headers_admin, "MI8", "Hotel MI8")
        r1 = _make_room(headers_admin, h1, "MI7-1")
        r2 = _make_room(headers_admin, h2, "MI8-1")
        _make_task(headers_admin, h1, r1)
        _make_task(headers_admin, h2, r2)
        mt = _make_scoped_user(db_session, "mi_mt4", "maintenance", h1)
        hh = _headers_for(mt)
        r = client.get(f"/api/maintenance?hotel_id={h2}", headers=hh)
        assert r.status_code == 200
        assert all(t["hotel_id"] == h1 for t in r.json())


# ===========================================================================
# 33-34. Response safety
# ===========================================================================

class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "MS1", "Hotel MS1")
        rid = _make_room(headers_admin, hid, "MS1-1")
        task = _make_task(headers_admin, hid, rid)
        for f in (
            "id", "hotel_id", "room_id", "room_number", "assigned_user_id",
            "status", "priority", "notes", "created_at", "updated_at",
        ):
            assert f in task, f"missing field: {f}"

    def test_response_no_unexpected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "MS2", "Hotel MS2")
        rid = _make_room(headers_admin, hid, "MS2-1")
        task = _make_task(headers_admin, hid, rid)
        for bad in ("password", "hashed_password", "token", "secret", "room", "hotel", "user"):
            assert bad not in task