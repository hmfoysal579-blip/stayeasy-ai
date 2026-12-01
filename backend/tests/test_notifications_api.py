"""Step 3.5 — Increment 5 — Notification API tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


def _make_hotel(headers, code, name):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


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


def _headers_for(user):
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _make_notification(headers, hotel_id, recipient_user_id, **overrides):
    payload = {
        "hotel_id": hotel_id,
        "recipient_user_id": recipient_user_id,
        "title": "Test title",
        "body": "Test body",
    }
    payload.update(overrides)
    r = client.post("/api/notifications", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def maintenance_user(db_session):
    u = User(
        username="nt_maint", email="nt_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="NT Maint", role="maintenance", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def restaurant_user(db_session):
    u = User(
        username="nt_rest", email="nt_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="NT Rest", role="restaurant", is_active=True,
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
        r = client.post("/api/notifications", json={"hotel_id": 1, "recipient_user_id": 1, "title": "x", "body": "y"})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        assert client.get("/api/notifications").status_code == 401

    def test_get_unauthenticated_401(self):
        assert client.get("/api/notifications/1").status_code == 401

    def test_mark_read_unauthenticated_401(self):
        assert client.put("/api/notifications/1/read").status_code == 401


# ===========================================================================
# 5-8. Create permission denials
# ===========================================================================

class TestCreateDenied:
    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping, db_session):
        h = _make_hotel(headers_admin, "ND1", "Hotel ND1")
        rec = _make_scoped_user(db_session, "nd1_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "t", "body": "b"},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance, db_session):
        h = _make_hotel(headers_admin, "ND2", "Hotel ND2")
        rec = _make_scoped_user(db_session, "nd2_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "t", "body": "b"},
            headers=headers_maintenance,
        )
        assert r.status_code == 403

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant, db_session):
        h = _make_hotel(headers_admin, "ND3", "Hotel ND3")
        rec = _make_scoped_user(db_session, "nd3_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "t", "body": "b"},
            headers=headers_restaurant,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest, db_session):
        h = _make_hotel(headers_admin, "ND4", "Hotel ND4")
        rec = _make_scoped_user(db_session, "nd4_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "t", "body": "b"},
            headers=headers_guest,
        )
        assert r.status_code == 403


# ===========================================================================
# 9-11. Create grants
# ===========================================================================

class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NG1", "Hotel NG1")
        rec = _make_scoped_user(db_session, "ng1_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "Hello", "body": "Hi there"},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["is_read"] is False
        assert r.json()["recipient_user_id"] == rec.id

    def test_manager_can_create_201(self, headers_admin, headers_manager, db_session):
        h = _make_hotel(headers_admin, "NG2", "Hotel NG2")
        rec = _make_scoped_user(db_session, "ng2_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "T", "body": "B"},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_reception_can_create_201(self, headers_admin, headers_reception, db_session):
        h = _make_hotel(headers_admin, "NG3", "Hotel NG3")
        rec = _make_scoped_user(db_session, "ng3_rec", "housekeeping", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "T", "body": "B"},
            headers=headers_reception,
        )
        assert r.status_code == 201


# ===========================================================================
# 12-17. Create validation
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_recipient_404(self, headers_admin):
        h = _make_hotel(headers_admin, "NV1", "Hotel NV1")
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": 999999, "title": "t", "body": "b"},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_cross_hotel_recipient_404(self, headers_admin, db_session):
        h1 = _make_hotel(headers_admin, "NV2", "Hotel NV2")
        h2 = _make_hotel(headers_admin, "NV3", "Hotel NV3")
        rec = _make_scoped_user(db_session, "nv3_rec", "reception", h2)
        rec_h = _headers_for(rec)  # scoped reception in h2
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h1, "recipient_user_id": rec.id, "title": "t", "body": "b"},
            headers=rec_h,
        )
        assert r.status_code == 404

    def test_missing_title_422(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NV4", "Hotel NV4")
        rec = _make_scoped_user(db_session, "nv4_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "body": "b"},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_missing_body_422(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NV5", "Hotel NV5")
        rec = _make_scoped_user(db_session, "nv5_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "t"},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_invalid_category_422(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NV6", "Hotel NV6")
        rec = _make_scoped_user(db_session, "nv6_rec", "reception", h)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h, "recipient_user_id": rec.id, "title": "t", "body": "b", "category": "bogus"},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_scoped_caller_wrong_hotel_id_404(self, headers_admin, db_session):
        h1 = _make_hotel(headers_admin, "NV7", "Hotel NV7")
        h2 = _make_hotel(headers_admin, "NV8", "Hotel NV8")
        rec = _make_scoped_user(db_session, "nv8_rec", "reception", h1)
        rec_h = _headers_for(rec)  # scoped reception in h1
        # Try to create with hotel_id=h2 (not their own)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h2, "recipient_user_id": rec.id, "title": "t", "body": "b"},
            headers=rec_h,
        )
        assert r.status_code == 404


# ===========================================================================
# 18-21. Read (own only)
# ===========================================================================

class TestReadOwnOnly:
    def test_list_returns_only_own(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NR1", "Hotel NR1")
        user_a = _make_scoped_user(db_session, "nr1_a", "reception", h)
        user_b = _make_scoped_user(db_session, "nr1_b", "reception", h)
        _make_notification(headers_admin, h, user_a.id, title="For A")
        _make_notification(headers_admin, h, user_b.id, title="For B")

        r_a = client.get("/api/notifications", headers=_headers_for(user_a))
        assert r_a.status_code == 200
        titles_a = [n["title"] for n in r_a.json()]
        assert "For A" in titles_a
        assert "For B" not in titles_a

    def test_get_own_200(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NR2", "Hotel NR2")
        user = _make_scoped_user(db_session, "nr2_u", "reception", h)
        notif = _make_notification(headers_admin, h, user.id)
        r = client.get(f"/api/notifications/{notif['id']}", headers=_headers_for(user))
        assert r.status_code == 200
        assert r.json()["id"] == notif["id"]

    def test_get_other_404(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NR3", "Hotel NR3")
        user_a = _make_scoped_user(db_session, "nr3_a", "reception", h)
        user_b = _make_scoped_user(db_session, "nr3_b", "reception", h)
        notif_b = _make_notification(headers_admin, h, user_b.id)
        r = client.get(f"/api/notifications/{notif_b['id']}", headers=_headers_for(user_a))
        assert r.status_code == 404

    def test_filter_by_is_read(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NR4", "Hotel NR4")
        user = _make_scoped_user(db_session, "nr4_u", "reception", h)
        unread = _make_notification(headers_admin, h, user.id, title="unread")
        read = _make_notification(headers_admin, h, user.id, title="will-be-read")
        user_h = _headers_for(user)
        client.put(f"/api/notifications/{read['id']}/read", headers=user_h)

        r_unread = client.get("/api/notifications?is_read=false", headers=user_h)
        titles = [n["title"] for n in r_unread.json()]
        assert "unread" in titles
        assert "will-be-read" not in titles


# ===========================================================================
# 22-25. Mark read
# ===========================================================================

class TestMarkRead:
    def test_own_mark_read_200(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NM1", "Hotel NM1")
        user = _make_scoped_user(db_session, "nm1_u", "reception", h)
        notif = _make_notification(headers_admin, h, user.id)
        r = client.put(f"/api/notifications/{notif['id']}/read", headers=_headers_for(user))
        assert r.status_code == 200
        assert r.json()["is_read"] is True

    def test_mark_read_idempotent(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NM2", "Hotel NM2")
        user = _make_scoped_user(db_session, "nm2_u", "reception", h)
        notif = _make_notification(headers_admin, h, user.id)
        user_h = _headers_for(user)
        first = client.put(f"/api/notifications/{notif['id']}/read", headers=user_h)
        assert first.status_code == 200
        second = client.put(f"/api/notifications/{notif['id']}/read", headers=user_h)
        assert second.status_code == 200
        assert second.json()["is_read"] is True

    def test_other_cannot_mark_read_404(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NM3", "Hotel NM3")
        user_a = _make_scoped_user(db_session, "nm3_a", "reception", h)
        user_b = _make_scoped_user(db_session, "nm3_b", "reception", h)
        notif_b = _make_notification(headers_admin, h, user_b.id)
        r = client.put(f"/api/notifications/{notif_b['id']}/read", headers=_headers_for(user_a))
        assert r.status_code == 404

    def test_mark_nonexistent_404(self, headers_admin):
        r = client.put("/api/notifications/999999/read", headers=headers_admin)
        assert r.status_code == 404


# ===========================================================================
# 26-28. Recipient isolation
# ===========================================================================

class TestRecipientIsolation:
    def test_user_a_cannot_get_b_404(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NI1", "Hotel NI1")
        a = _make_scoped_user(db_session, "ni1_a", "reception", h)
        b = _make_scoped_user(db_session, "ni1_b", "reception", h)
        notif_b = _make_notification(headers_admin, h, b.id)
        assert client.get(f"/api/notifications/{notif_b['id']}", headers=_headers_for(a)).status_code == 404

    def test_user_a_cannot_mark_b_404(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NI2", "Hotel NI2")
        a = _make_scoped_user(db_session, "ni2_a", "reception", h)
        b = _make_scoped_user(db_session, "ni2_b", "reception", h)
        notif_b = _make_notification(headers_admin, h, b.id)
        assert client.put(f"/api/notifications/{notif_b['id']}/read", headers=_headers_for(a)).status_code == 404

    def test_list_excludes_others(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NI3", "Hotel NI3")
        a = _make_scoped_user(db_session, "ni3_a", "reception", h)
        b = _make_scoped_user(db_session, "ni3_b", "reception", h)
        _make_notification(headers_admin, h, b.id, title="For B")
        rows = client.get("/api/notifications", headers=_headers_for(a)).json()
        assert not any(n["title"] == "For B" for n in rows)


# ===========================================================================
# 29-31. Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_create_cross_hotel_recipient_404(self, headers_admin, db_session):
        h1 = _make_hotel(headers_admin, "NH1", "Hotel NH1")
        h2 = _make_hotel(headers_admin, "NH2", "Hotel NH2")
        rec1 = _make_scoped_user(db_session, "nh1_rec", "reception", h1)
        rec2 = _make_scoped_user(db_session, "nh2_rec", "reception", h2)
        rec1_h = _headers_for(rec1)  # scoped in h1
        # Try to create for rec2 (in h2)
        r = client.post(
            "/api/notifications",
            json={"hotel_id": h2, "recipient_user_id": rec2.id, "title": "t", "body": "b"},
            headers=rec1_h,
        )
        assert r.status_code == 404

    def test_scoped_user_list_does_not_leak_other_hotel(self, headers_admin, db_session):
        h1 = _make_hotel(headers_admin, "NH3", "Hotel NH3")
        h2 = _make_hotel(headers_admin, "NH4", "Hotel NH4")
        a = _make_scoped_user(db_session, "nh3_a", "reception", h1)
        _make_notification(headers_admin, h1, a.id, title="mine")
        # global admin creates one for h2
        b = _make_scoped_user(db_session, "nh4_b", "reception", h2)
        _make_notification(headers_admin, h2, b.id, title="theirs")
        rows = client.get("/api/notifications", headers=_headers_for(a)).json()
        assert all(n["hotel_id"] == h1 for n in rows)

    def test_global_admin_create_appears_only_for_recipient(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NH5", "Hotel NH5")
        a = _make_scoped_user(db_session, "nh5_a", "reception", h)
        b = _make_scoped_user(db_session, "nh5_b", "reception", h)
        _make_notification(headers_admin, h, a.id, title="for-A")
        assert any(n["title"] == "for-A" for n in client.get("/api/notifications", headers=_headers_for(a)).json())
        assert not any(n["title"] == "for-A" for n in client.get("/api/notifications", headers=_headers_for(b)).json())


# ===========================================================================
# 32-33. Response safety
# ===========================================================================

class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NS1", "Hotel NS1")
        rec = _make_scoped_user(db_session, "ns1_rec", "reception", h)
        notif = _make_notification(headers_admin, h, rec.id)
        for f in (
            "id", "hotel_id", "recipient_user_id", "category",
            "title", "body", "is_read", "created_at", "updated_at",
        ):
            assert f in notif, f"missing: {f}"

    def test_response_no_unexpected_fields(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "NS2", "Hotel NS2")
        rec = _make_scoped_user(db_session, "ns2_rec", "reception", h)
        notif = _make_notification(headers_admin, h, rec.id)
        for bad in ("password", "hashed_password", "token", "secret", "user", "hotel", "recipient"):
            assert bad not in notif