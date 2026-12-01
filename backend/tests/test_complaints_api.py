"""Step 3.5 — Increment 3 — Complaint API tests."""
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


def _make_guest(headers, hotel_id, first_name="Complainer", last_name="Guest"):
    r = client.post(
        "/api/guests",
        json={"hotel_id": hotel_id, "first_name": first_name, "last_name": last_name},
        headers=headers,
    )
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


def _make_complaint(headers, hotel_id, guest_id, **overrides):
    payload = {
        "hotel_id": hotel_id,
        "guest_id": guest_id,
        "subject": "Test subject",
        "description": "Test description",
    }
    payload.update(overrides)
    r = client.post("/api/complaints", json=payload, headers=headers)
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
def restaurant_user(db_session):
    u = User(
        username="cp_rest", email="cp_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="CP Rest", role="restaurant", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def headers_restaurant(restaurant_user):
    return _headers_for(restaurant_user)


# ===========================================================================
# 1-4. Authentication
# ===========================================================================

class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/complaints", json={"hotel_id": 1, "guest_id": 1, "subject": "x", "description": "y"})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        assert client.get("/api/complaints").status_code == 401

    def test_get_unauthenticated_401(self):
        assert client.get("/api/complaints/1").status_code == 401

    def test_update_unauthenticated_401(self):
        assert client.put("/api/complaints/1", json={"status": "resolved"}).status_code == 401


# ===========================================================================
# 5-7. Create permission denials
# (reception CAN create — only housekeeping, restaurant, guest denied)
# ===========================================================================

class TestCreateDenied:
    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "CPD1", "Hotel CPD1")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "s", "description": "d"},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant):
        hid = _make_hotel(headers_admin, "CPD2", "Hotel CPD2")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "s", "description": "d"},
            headers=headers_restaurant,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest):
        hid = _make_hotel(headers_admin, "CPD3", "Hotel CPD3")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "s", "description": "d"},
            headers=headers_guest,
        )
        assert r.status_code == 403


# ===========================================================================
# 8-10. Create grants
# ===========================================================================

class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPG1", "Hotel CPG1")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "Noisy", "description": "Neighbors"},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["status"] == "open"

    def test_manager_can_create_201(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "CPG2", "Hotel CPG2")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "Cold", "description": "No hot water"},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_reception_can_create_201(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "CPG3", "Hotel CPG3")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "Dirty", "description": "Room not clean"},
            headers=headers_reception,
        )
        assert r.status_code == 201


# ===========================================================================
# 11-12. View denials
# ===========================================================================

class TestViewDenied:
    def test_housekeeping_cannot_view_403(self, headers_housekeeping):
        assert client.get("/api/complaints", headers=headers_housekeeping).status_code == 403

    def test_restaurant_cannot_view_403(self, headers_restaurant):
        assert client.get("/api/complaints", headers=headers_restaurant).status_code == 403


# ===========================================================================
# 13-19. Create validation
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/complaints",
            json={"hotel_id": 999999, "guest_id": 1, "subject": "s", "description": "d"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_guest_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPV1", "Hotel CPV1")
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": 999999, "subject": "s", "description": "d"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_room_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPV2", "Hotel CPV2")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "room_id": 999999, "subject": "s", "description": "d"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_guest_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "CPV3", "Hotel CPV3")
        h2 = _make_hotel(headers_admin, "CPV4", "Hotel CPV4")
        gid = _make_guest(headers_admin, h2)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": h1, "guest_id": gid, "subject": "s", "description": "d"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_room_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "CPV5", "Hotel CPV5")
        h2 = _make_hotel(headers_admin, "CPV6", "Hotel CPV6")
        gid = _make_guest(headers_admin, h1)
        rid = _make_room(headers_admin, h2, "CPV6-1")
        r = client.post(
            "/api/complaints",
            json={"hotel_id": h1, "guest_id": gid, "room_id": rid, "subject": "s", "description": "d"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_missing_subject_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPV7", "Hotel CPV7")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "description": "d"},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_missing_description_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPV8", "Hotel CPV8")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "s"},
            headers=headers_admin,
        )
        assert r.status_code == 422


# ===========================================================================
# 20-23. Read
# ===========================================================================

class TestRead:
    def test_admin_lists_all(self, headers_admin):
        h1 = _make_hotel(headers_admin, "CPR1", "Hotel CPR1")
        h2 = _make_hotel(headers_admin, "CPR2", "Hotel CPR2")
        g1 = _make_guest(headers_admin, h1)
        g2 = _make_guest(headers_admin, h2)
        _make_complaint(headers_admin, h1, g1)
        _make_complaint(headers_admin, h2, g2)
        r = client.get("/api/complaints", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {c["hotel_id"] for c in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_lists_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "CPR3", "Hotel CPR3")
        h2 = _make_hotel(headers_admin, "CPR4", "Hotel CPR4")
        g1 = _make_guest(headers_admin, h1)
        g2 = _make_guest(headers_admin, h2)
        _make_complaint(headers_admin, h1, g1)
        _make_complaint(headers_admin, h2, g2)
        rec = _make_scoped_user(db_session, "cpr_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.get("/api/complaints", headers=hh)
        assert r.status_code == 200
        assert all(c["hotel_id"] == h1 for c in r.json())

    def test_get_missing_404(self, headers_admin):
        assert client.get("/api/complaints/999999", headers=headers_admin).status_code == 404

    def test_filter_by_status(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPR5", "Hotel CPR5")
        gid = _make_guest(headers_admin, hid)
        _make_complaint(headers_admin, hid, gid, status="open")
        _make_complaint(headers_admin, hid, gid, status="resolved")
        r = client.get("/api/complaints?status=resolved", headers=headers_admin)
        assert r.status_code == 200
        rows = r.json()
        assert all(c["status"] == "resolved" for c in rows)
        assert len(rows) >= 1


# ===========================================================================
# 24-27. Update
# ===========================================================================

class TestUpdate:
    def test_admin_updates_status_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPU1", "Hotel CPU1")
        gid = _make_guest(headers_admin, hid)
        c = _make_complaint(headers_admin, hid, gid)
        r = client.put(
            f"/api/complaints/{c['id']}",
            json={"status": "in_progress"},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["status"] == "in_progress"

    def test_reception_updates_200(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "CPU2", "Hotel CPU2")
        gid = _make_guest(headers_admin, hid)
        c = _make_complaint(headers_admin, hid, gid)
        r = client.put(
            f"/api/complaints/{c['id']}",
            json={"status": "resolved", "resolution_notes": "Fixed AC"},
            headers=headers_reception,
        )
        assert r.status_code == 200
        assert r.json()["resolution_notes"] == "Fixed AC"

    def test_housekeeping_cannot_update_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "CPU3", "Hotel CPU3")
        gid = _make_guest(headers_admin, hid)
        c = _make_complaint(headers_admin, hid, gid)
        r = client.put(
            f"/api/complaints/{c['id']}",
            json={"status": "resolved"},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_update_missing_404(self, headers_admin):
        assert client.put(
            "/api/complaints/999999", json={"status": "resolved"}, headers=headers_admin
        ).status_code == 404


# ===========================================================================
# 28-31. Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "CPI1", "Hotel CPI1")
        h2 = _make_hotel(headers_admin, "CPI2", "Hotel CPI2")
        g2 = _make_guest(headers_admin, h2)
        foreign = _make_complaint(headers_admin, h2, g2)
        rec = _make_scoped_user(db_session, "cpi_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.get(f"/api/complaints/{foreign['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "CPI3", "Hotel CPI3")
        h2 = _make_hotel(headers_admin, "CPI4", "Hotel CPI4")
        g2 = _make_guest(headers_admin, h2)
        foreign = _make_complaint(headers_admin, h2, g2)
        rec = _make_scoped_user(db_session, "cpi_rec2", "reception", h1)
        hh = _headers_for(rec)
        r = client.put(
            f"/api/complaints/{foreign['id']}",
            json={"status": "resolved"},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_create_for_foreign_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "CPI5", "Hotel CPI5")
        h2 = _make_hotel(headers_admin, "CPI6", "Hotel CPI6")
        g2 = _make_guest(headers_admin, h2)
        rec = _make_scoped_user(db_session, "cpi_rec3", "reception", h1)
        hh = _headers_for(rec)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": h2, "guest_id": g2, "subject": "s", "description": "d"},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_query_param_ignored(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "CPI7", "Hotel CPI7")
        h2 = _make_hotel(headers_admin, "CPI8", "Hotel CPI8")
        g1 = _make_guest(headers_admin, h1)
        g2 = _make_guest(headers_admin, h2)
        _make_complaint(headers_admin, h1, g1)
        _make_complaint(headers_admin, h2, g2)
        rec = _make_scoped_user(db_session, "cpi_rec4", "reception", h1)
        hh = _headers_for(rec)
        r = client.get(f"/api/complaints?hotel_id={h2}", headers=hh)
        assert r.status_code == 200
        assert all(c["hotel_id"] == h1 for c in r.json())


# ===========================================================================
# 32-33. Response safety
# ===========================================================================

class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPS1", "Hotel CPS1")
        gid = _make_guest(headers_admin, hid)
        c = _make_complaint(headers_admin, hid, gid)
        for f in (
            "id", "hotel_id", "guest_id", "room_id", "subject", "description",
            "status", "priority", "resolution_notes", "created_at", "updated_at",
        ):
            assert f in c, f"missing field: {f}"

    def test_response_no_unexpected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPS2", "Hotel CPS2")
        gid = _make_guest(headers_admin, hid)
        c = _make_complaint(headers_admin, hid, gid)
        for bad in ("password", "hashed_password", "token", "secret", "guest", "hotel", "room", "user"):
            assert bad not in c


# ===========================================================================
# 34-35. Optional room
# ===========================================================================

class TestOptionalRoom:
    def test_create_without_room_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "CPO1", "Hotel CPO1")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/complaints",
            json={"hotel_id": hid, "guest_id": gid, "subject": "Lobby noise", "description": "Loud music in lobby"},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["room_id"] is None