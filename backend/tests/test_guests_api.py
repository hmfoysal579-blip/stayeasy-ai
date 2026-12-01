"""Step 3.3 Guest API tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.database.models.user import User
from backend.app.database.models.guest import Guest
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


def _make_guest(headers, hotel_id, first_name="John", last_name="Doe", **overrides):
    payload = {
        "hotel_id": hotel_id,
        "first_name": first_name,
        "last_name": last_name,
    }
    payload.update(overrides)
    r = client.post("/api/guests", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _make_scoped_user(db_session, username, role, hotel_id):
    user = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password("password123"),
        full_name=username,
        role=role,
        hotel_id=hotel_id,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _headers_for(user):
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def maintenance_user(db_session):
    user = User(
        username="guest_maint_user",
        email="guest_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="Guest Maintenance",
        role="maintenance",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def restaurant_user(db_session):
    user = User(
        username="guest_rest_user",
        email="guest_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="Guest Restaurant",
        role="restaurant",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def headers_maintenance(maintenance_user):
    return _headers_for(maintenance_user)


@pytest.fixture
def headers_restaurant(restaurant_user):
    return _headers_for(restaurant_user)


# ===========================================================================
# Authentication — items 1-5
# ===========================================================================

class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/guests", json={"hotel_id": 1, "first_name": "A", "last_name": "B"})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        r = client.get("/api/guests")
        assert r.status_code == 401

    def test_get_unauthenticated_401(self):
        r = client.get("/api/guests/1")
        assert r.status_code == 401

    def test_update_unauthenticated_401(self):
        r = client.put("/api/guests/1", json={"first_name": "X"})
        assert r.status_code == 401

    def test_delete_unauthenticated_401(self):
        r = client.delete("/api/guests/1")
        assert r.status_code == 401


# ===========================================================================
# Permission denials on create — items 6-9
# ===========================================================================

class TestCreateDenied:
    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "GD001", "Hotel GD1")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "A", "last_name": "B"},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, "GD002", "Hotel GD2")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "A", "last_name": "B"},
            headers=headers_maintenance,
        )
        assert r.status_code == 403

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant):
        hid = _make_hotel(headers_admin, "GD003", "Hotel GD3")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "A", "last_name": "B"},
            headers=headers_restaurant,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest):
        hid = _make_hotel(headers_admin, "GD004", "Hotel GD4")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "A", "last_name": "B"},
            headers=headers_guest,
        )
        assert r.status_code == 403


# ===========================================================================
# Permission grants on create — items 10-12
# ===========================================================================

class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "GG001", "Hotel GG1")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "Alice", "last_name": "Smith"},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["first_name"] == "Alice"

    def test_manager_can_create_201(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "GG002", "Hotel GG2")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "Bob", "last_name": "Jones"},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_reception_can_create_201(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "GG003", "Hotel GG3")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "Cara", "last_name": "Diaz"},
            headers=headers_reception,
        )
        assert r.status_code == 201


# ===========================================================================
# Permission denial on view — item 13
# ===========================================================================

class TestViewDenied:
    def test_housekeeping_cannot_view_403(self, headers_housekeeping):
        r = client.get("/api/guests", headers=headers_housekeeping)
        assert r.status_code == 403


# ===========================================================================
# Create validation — items 14-19
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/guests",
            json={"hotel_id": 999999, "first_name": "A", "last_name": "B"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_scoped_user_foreign_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "GV001", "Hotel Own")
        h2 = _make_hotel(headers_admin, "GV002", "Hotel Foreign")
        rec = _make_scoped_user(db_session, "gv_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.post(
            "/api/guests",
            json={"hotel_id": h2, "first_name": "A", "last_name": "B"},
            headers=hh,
        )
        assert r.status_code == 404

    def test_duplicate_email_in_hotel_409(self, headers_admin):
        hid = _make_hotel(headers_admin, "GV003", "Hotel Dup")
        _make_guest(headers_admin, hid, email="dup@example.com")
        r = client.post(
            "/api/guests",
            json={
                "hotel_id": hid,
                "first_name": "Other",
                "last_name": "Person",
                "email": "dup@example.com",
            },
            headers=headers_admin,
        )
        assert r.status_code == 409

    def test_same_email_two_hotels_both_201(self, headers_admin):
        h1 = _make_hotel(headers_admin, "GV004", "Hotel A")
        h2 = _make_hotel(headers_admin, "GV005", "Hotel B")
        r1 = client.post(
            "/api/guests",
            json={"hotel_id": h1, "first_name": "A", "last_name": "A", "email": "shared@example.com"},
            headers=headers_admin,
        )
        r2 = client.post(
            "/api/guests",
            json={"hotel_id": h2, "first_name": "B", "last_name": "B", "email": "shared@example.com"},
            headers=headers_admin,
        )
        assert r1.status_code == 201
        assert r2.status_code == 201

    def test_missing_required_field_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "GV006", "Hotel Miss")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "last_name": "No First"},  # missing first_name
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_empty_first_name_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "GV007", "Hotel Empty")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "", "last_name": "B"},
            headers=headers_admin,
        )
        assert r.status_code == 422


# ===========================================================================
# Read — items 20-23
# ===========================================================================

class TestRead:
    def test_admin_lists_all_hotels_200(self, headers_admin):
        h1 = _make_hotel(headers_admin, "GR001", "Hotel R1")
        h2 = _make_hotel(headers_admin, "GR002", "Hotel R2")
        _make_guest(headers_admin, h1, first_name="A")
        _make_guest(headers_admin, h2, first_name="B")
        r = client.get("/api/guests", headers=headers_admin)
        assert r.status_code == 200
        rows = r.json()
        hotel_ids = {g["hotel_id"] for g in rows}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_user_lists_only_own_hotel_200(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "GR003", "Hotel Own")
        h2 = _make_hotel(headers_admin, "GR004", "Hotel Other")
        _make_guest(headers_admin, h1, first_name="Own")
        _make_guest(headers_admin, h2, first_name="Other")
        rec = _make_scoped_user(db_session, "gr_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.get("/api/guests", headers=hh)
        assert r.status_code == 200
        rows = r.json()
        assert rows and all(g["hotel_id"] == h1 for g in rows)

    def test_scoped_user_query_param_ignored(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "GR005", "Hotel Own")
        h2 = _make_hotel(headers_admin, "GR006", "Hotel Other")
        _make_guest(headers_admin, h1, first_name="A")
        _make_guest(headers_admin, h2, first_name="B")
        rec = _make_scoped_user(db_session, "gr_rec2", "reception", h1)
        hh = _headers_for(rec)
        r = client.get(f"/api/guests?hotel_id={h2}", headers=hh)
        assert r.status_code == 200
        rows = r.json()
        assert all(g["hotel_id"] == h1 for g in rows)

    def test_get_missing_404(self, headers_admin):
        r = client.get("/api/guests/999999", headers=headers_admin)
        assert r.status_code == 404


# ===========================================================================
# Update — items 24-27
# ===========================================================================

class TestUpdate:
    def test_admin_can_update_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "GU001", "Hotel U1")
        guest = _make_guest(headers_admin, hid, first_name="Original")
        r = client.put(
            f"/api/guests/{guest['id']}",
            json={"first_name": "Updated"},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["first_name"] == "Updated"

    def test_manager_can_update_200(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "GU002", "Hotel U2")
        guest = _make_guest(headers_admin, hid)
        r = client.put(
            f"/api/guests/{guest['id']}",
            json={"last_name": "NewLast"},
            headers=headers_manager,
        )
        assert r.status_code == 200

    def test_duplicate_email_on_update_409(self, headers_admin):
        hid = _make_hotel(headers_admin, "GU003", "Hotel U3")
        g1 = _make_guest(headers_admin, hid, first_name="A", email="a@example.com")
        g2 = _make_guest(headers_admin, hid, first_name="B", email="b@example.com")
        r = client.put(
            f"/api/guests/{g2['id']}",
            json={"email": "a@example.com"},
            headers=headers_admin,
        )
        assert r.status_code == 409

    def test_hotel_id_cannot_be_changed(self, headers_admin):
        h1 = _make_hotel(headers_admin, "GU004", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "GU005", "Hotel Other")
        guest = _make_guest(headers_admin, h1, first_name="Original")
        r = client.put(
            f"/api/guests/{guest['id']}",
            json={"first_name": "Changed", "hotel_id": h2},
            headers=headers_admin,
        )
        # hotel_id is not in GuestUpdate; extra field is ignored by Pydantic.
        assert r.status_code in (200, 422)
        check = client.get(f"/api/guests/{guest['id']}", headers=headers_admin).json()
        assert check["hotel_id"] == h1


# ===========================================================================
# Delete — items 28-30
# ===========================================================================

class TestDelete:
    def test_admin_delete_soft_200_and_row_retained(self, headers_admin, db_session):
        hid = _make_hotel(headers_admin, "GD101", "Hotel D1")
        guest = _make_guest(headers_admin, hid)
        r = client.delete(f"/api/guests/{guest['id']}", headers=headers_admin)
        assert r.status_code == 200

        row = db_session.query(Guest).filter(Guest.id == guest["id"]).first()
        assert row is not None
        assert row.is_active is False

    def test_reception_cannot_delete_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "GD102", "Hotel D2")
        guest = _make_guest(headers_admin, hid)
        r = client.delete(f"/api/guests/{guest['id']}", headers=headers_reception)
        assert r.status_code == 403

    def test_manager_cannot_delete_403(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "GD103", "Hotel D3")
        guest = _make_guest(headers_admin, hid)
        r = client.delete(f"/api/guests/{guest['id']}", headers=headers_manager)
        assert r.status_code == 403


# ===========================================================================
# Hotel isolation — items 31-35
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_user_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "GI001", "Hotel Own")
        h2 = _make_hotel(headers_admin, "GI002", "Hotel Foreign")
        foreign_guest = _make_guest(headers_admin, h2, first_name="Foreign")
        rec = _make_scoped_user(db_session, "gi_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.get(f"/api/guests/{foreign_guest['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_user_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "GI003", "Hotel Own")
        h2 = _make_hotel(headers_admin, "GI004", "Hotel Foreign")
        foreign_guest = _make_guest(headers_admin, h2)
        rec = _make_scoped_user(db_session, "gi_rec2", "reception", h1)
        hh = _headers_for(rec)
        r = client.put(
            f"/api/guests/{foreign_guest['id']}",
            json={"first_name": "Hijack"},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_user_delete_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "GI005", "Hotel Own")
        h2 = _make_hotel(headers_admin, "GI006", "Hotel Foreign")
        foreign_guest = _make_guest(headers_admin, h2)
        # Use admin to hold guest.delete permission but scope admin to h1
        adm = _make_scoped_user(db_session, "gi_adm", "admin", h1)
        hh = _headers_for(adm)
        r = client.delete(f"/api/guests/{foreign_guest['id']}", headers=hh)
        assert r.status_code == 404

    def test_soft_deleted_not_in_list(self, headers_admin):
        hid = _make_hotel(headers_admin, "GI007", "Hotel Soft")
        guest = _make_guest(headers_admin, hid)
        client.delete(f"/api/guests/{guest['id']}", headers=headers_admin)
        r = client.get("/api/guests", headers=headers_admin)
        assert not any(g["id"] == guest["id"] for g in r.json())

    def test_soft_deleted_get_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "GI008", "Hotel Soft2")
        guest = _make_guest(headers_admin, hid)
        client.delete(f"/api/guests/{guest['id']}", headers=headers_admin)
        r = client.get(f"/api/guests/{guest['id']}", headers=headers_admin)
        assert r.status_code == 404


# ===========================================================================
# Response safety — items 36-37
# ===========================================================================

class TestResponseSafety:
    def test_response_contains_expected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "GS001", "Hotel Safe")
        guest = _make_guest(headers_admin, hid)
        for f in (
            "id", "hotel_id", "first_name", "last_name", "email", "phone",
            "address_line1", "address_line2", "city", "country", "postal_code",
            "is_active", "created_at", "updated_at",
        ):
            assert f in guest, f"missing field: {f}"

    def test_response_contains_no_unexpected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "GS002", "Hotel Safe2")
        guest = _make_guest(headers_admin, hid)
        for bad in (
            "id_document_number", "id_document_type", "notes", "user_id",
            "vip_status", "last_stay_date", "total_stays",
            "password", "hashed_password", "token", "secret",
        ):
            assert bad not in guest, f"unexpected field leaked: {bad}"


# ===========================================================================
# Field validation — items 38-39
# ===========================================================================

class TestFieldValidation:
    def test_empty_last_name_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "GF001", "Hotel F1")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "A", "last_name": ""},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_invalid_email_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "GF002", "Hotel F2")
        r = client.post(
            "/api/guests",
            json={"hotel_id": hid, "first_name": "A", "last_name": "B", "email": "not-an-email"},
            headers=headers_admin,
        )
        assert r.status_code == 422