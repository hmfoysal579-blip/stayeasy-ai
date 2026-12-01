
"""Step 3.2-D access-control tests.

Policy:
  - User.hotel_id is None -> global (sees everything, permissions apply).
  - User.hotel_id is set  -> scoped to that hotel.
  - Cross-hotel access returns 404 (hides existence).
  - Scoped users cannot create hotels (403).
  - Scoped users cannot create rooms under another hotel (404).
"""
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
# Local helpers
# ---------------------------------------------------------------------------

def _headers_for(user):
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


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


def _make_hotel(headers, code, name):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_room(headers, hotel_id, room_number, room_type="Standard"):
    r = client.post(
        "/api/rooms",
        json={
            "hotel_id": hotel_id,
            "room_number": room_number,
            "room_type": room_type,
            "capacity": 2,
            "base_price": 100.00,
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


# ===========================================================================
# Global users keep existing behavior
# ===========================================================================

class TestGlobalUser:
    def test_admin_sees_all_hotels(self, headers_admin):
        h1 = _make_hotel(headers_admin, "G001", "Hotel A")
        h2 = _make_hotel(headers_admin, "G002", "Hotel B")
        r = client.get("/api/hotels", headers=headers_admin)
        assert r.status_code == 200
        ids = {h["id"] for h in r.json()}
        assert h1 in ids and h2 in ids

    def test_admin_sees_all_rooms(self, headers_admin):
        h1 = _make_hotel(headers_admin, "G003", "Hotel C")
        h2 = _make_hotel(headers_admin, "G004", "Hotel D")
        _make_room(headers_admin, h1, "101")
        _make_room(headers_admin, h2, "101")
        r = client.get("/api/rooms", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {x["hotel_id"] for x in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_admin_can_get_any_room(self, headers_admin):
        h1 = _make_hotel(headers_admin, "G005", "Hotel E")
        h2 = _make_hotel(headers_admin, "G006", "Hotel F")
        r1 = _make_room(headers_admin, h1, "201")
        r2 = _make_room(headers_admin, h2, "202")
        assert client.get(f"/api/rooms/{r1['id']}", headers=headers_admin).status_code == 200
        assert client.get(f"/api/rooms/{r2['id']}", headers=headers_admin).status_code == 200


# ===========================================================================
# Scoped user - own hotel access
# ===========================================================================

class TestScopedOwnHotelRead:
    def test_scoped_reception_lists_only_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "S001", "Hotel Own")
        h2 = _make_hotel(headers_admin, "S002", "Hotel Other")
        user = _make_scoped_user(db_session, "rec_own", "reception", h1)
        hh = _headers_for(user)

        r = client.get("/api/hotels", headers=hh)
        assert r.status_code == 200
        ids = [h["id"] for h in r.json()]
        assert ids == [h1]
        assert h2 not in ids

    def test_scoped_reception_can_get_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "S003", "Hotel Own")
        user = _make_scoped_user(db_session, "rec_own2", "reception", h1)
        hh = _headers_for(user)
        r = client.get(f"/api/hotels/{h1}", headers=hh)
        assert r.status_code == 200
        assert r.json()["id"] == h1

    def test_scoped_reception_lists_only_own_rooms(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "S004", "Hotel Own")
        h2 = _make_hotel(headers_admin, "S005", "Hotel Other")
        _make_room(headers_admin, h1, "101")
        _make_room(headers_admin, h2, "101")
        user = _make_scoped_user(db_session, "rec_own3", "reception", h1)
        hh = _headers_for(user)

        r = client.get("/api/rooms", headers=hh)
        assert r.status_code == 200
        rows = r.json()
        assert rows
        assert all(x["hotel_id"] == h1 for x in rows)

    def test_scoped_reception_can_get_own_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "S006", "Hotel Own")
        room = _make_room(headers_admin, h1, "301")
        user = _make_scoped_user(db_session, "rec_own4", "reception", h1)
        hh = _headers_for(user)
        r = client.get(f"/api/rooms/{room['id']}", headers=hh)
        assert r.status_code == 200
        assert r.json()["id"] == room["id"]


# ===========================================================================
# Scoped user - cross-hotel denied with 404
# ===========================================================================

class TestScopedCrossHotelDenied:
    def test_scoped_reception_cannot_get_other_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "X001", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "X002", "Hotel Foreign")
        user = _make_scoped_user(db_session, "rec_x1", "reception", h1)
        hh = _headers_for(user)
        r = client.get(f"/api/hotels/{h2}", headers=hh)
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_scoped_reception_cannot_get_other_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "X003", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "X004", "Hotel Foreign")
        foreign_room = _make_room(headers_admin, h2, "401")
        user = _make_scoped_user(db_session, "rec_x2", "reception", h1)
        hh = _headers_for(user)
        r = client.get(f"/api/rooms/{foreign_room['id']}", headers=hh)
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_scoped_reception_ignores_other_hotel_id_query_param(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "X005", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "X006", "Hotel Foreign")
        _make_room(headers_admin, h1, "501")
        _make_room(headers_admin, h2, "501")
        user = _make_scoped_user(db_session, "rec_x3", "reception", h1)
        hh = _headers_for(user)
        # Ask for the OTHER hotel via query param; server must ignore it.
        r = client.get(f"/api/rooms?hotel_id={h2}", headers=hh)
        assert r.status_code == 200
        rows = r.json()
        assert all(x["hotel_id"] == h1 for x in rows)

    def test_scoped_housekeeping_cannot_get_other_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "X007", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "X008", "Hotel Foreign")
        foreign = _make_room(headers_admin, h2, "601")
        user = _make_scoped_user(db_session, "hk_x1", "housekeeping", h1)
        hh = _headers_for(user)
        assert client.get(f"/api/rooms/{foreign['id']}", headers=hh).status_code == 404

    def test_scoped_guest_cannot_get_other_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "X009", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "X010", "Hotel Foreign")
        foreign = _make_room(headers_admin, h2, "701")
        user = _make_scoped_user(db_session, "guest_x1", "guest", h1)
        hh = _headers_for(user)
        assert client.get(f"/api/rooms/{foreign['id']}", headers=hh).status_code == 404

    def test_scoped_guest_lists_only_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "X011", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "X012", "Hotel Foreign")
        _make_room(headers_admin, h1, "801")
        _make_room(headers_admin, h2, "801")
        user = _make_scoped_user(db_session, "guest_x2", "guest", h1)
        hh = _headers_for(user)
        rows = client.get("/api/rooms", headers=hh).json()
        assert rows and all(x["hotel_id"] == h1 for x in rows)


# ===========================================================================
# Scoped room creation
# ===========================================================================

class TestScopedRoomCreate:
    def test_scoped_manager_creates_in_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "M001", "Hotel Mine")
        m = _make_scoped_user(db_session, "mgr_m1", "manager", h1)
        hh = _headers_for(m)
        r = client.post(
            "/api/rooms",
            json={"hotel_id": h1, "room_number": "901", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=hh,
        )
        assert r.status_code == 201
        assert r.json()["hotel_id"] == h1

    def test_scoped_manager_cannot_create_in_other_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "M002", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "M003", "Hotel Foreign")
        m = _make_scoped_user(db_session, "mgr_m2", "manager", h1)
        hh = _headers_for(m)
        r = client.post(
            "/api/rooms",
            json={"hotel_id": h2, "room_number": "902", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=hh,
        )
        assert r.status_code == status.HTTP_404_NOT_FOUND


# ===========================================================================
# Scoped room mutation
# ===========================================================================

class TestScopedRoomMutation:
    def test_scoped_manager_can_update_own_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "N001", "Hotel Mine")
        room = _make_room(headers_admin, h1, "A1")
        m = _make_scoped_user(db_session, "mgr_n1", "manager", h1)
        hh = _headers_for(m)
        r = client.put(f"/api/rooms/{room['id']}", json={"capacity": 4}, headers=hh)
        assert r.status_code == 200
        assert r.json()["capacity"] == 4

    def test_scoped_manager_cannot_update_other_hotel_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "N002", "Hotel Mine")
        h2 = _make_hotel(headers_admin, "N003", "Hotel Foreign")
        foreign = _make_room(headers_admin, h2, "A2")
        m = _make_scoped_user(db_session, "mgr_n2", "manager", h1)
        hh = _headers_for(m)
        r = client.put(f"/api/rooms/{foreign['id']}", json={"capacity": 4}, headers=hh)
        assert r.status_code == status.HTTP_404_NOT_FOUND


# ===========================================================================
# Hotel creation gating
# ===========================================================================

class TestHotelCreateBlocked:
    def test_global_admin_can_create_hotel(self, headers_admin):
        r = client.post(
            "/api/hotels",
            json={"name": "Brand New", "code": "NEW001"},
            headers=headers_admin,
        )
        assert r.status_code == 201

    def test_scoped_manager_cannot_create_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "B001", "Hotel Mine")
        m = _make_scoped_user(db_session, "mgr_b1", "manager", h1)
        hh = _headers_for(m)
        r = client.post(
            "/api/hotels",
            json={"name": "Should Fail", "code": "FAIL001"},
            headers=hh,
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN


# ===========================================================================
# User management hotel scope
# ===========================================================================

class TestUserManagementHotelScope:
    def test_create_user_with_valid_hotel_id(self, headers_admin):
        h1 = _make_hotel(headers_admin, "UM001", "Hotel Scope")
        r = client.post(
            "/api/users",
            json={
                "username": "scoped_user1",
                "email": "scoped_user1@test.com",
                "password": "Password123!",
                "full_name": "Scoped User",
                "role": "reception",
                "hotel_id": h1,
            },
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["hotel_id"] == h1

    def test_create_user_with_invalid_hotel_id_returns_404(self, headers_admin):
        r = client.post(
            "/api/users",
            json={
                "username": "scoped_user2",
                "email": "scoped_user2@test.com",
                "password": "Password123!",
                "full_name": "Scoped User",
                "role": "reception",
                "hotel_id": 999999,
            },
            headers=headers_admin,
        )
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_update_user_omitting_hotel_id_preserves_value(self, headers_admin):
        h1 = _make_hotel(headers_admin, "UM002", "Hotel Scope")
        h2 = _make_hotel(headers_admin, "UM003", "Hotel Other")
        c = client.post(
            "/api/users",
            json={
                "username": "scoped_user3",
                "email": "scoped_user3@test.com",
                "password": "Password123!",
                "full_name": "Scoped User",
                "role": "reception",
                "hotel_id": h1,
            },
            headers=headers_admin,
        )
        uid = c.json()["id"]
        r = client.put(
            f"/api/users/{uid}",
            json={"email": "new3@test.com"},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["hotel_id"] == h1  # preserved
        assert r.json()["email"] == "new3@test.com"

    def test_update_user_explicit_null_clears_scope(self, headers_admin):
        h1 = _make_hotel(headers_admin, "UM004", "Hotel Scope")
        c = client.post(
            "/api/users",
            json={
                "username": "scoped_user4",
                "email": "scoped_user4@test.com",
                "password": "Password123!",
                "full_name": "Scoped User",
                "role": "reception",
                "hotel_id": h1,
            },
            headers=headers_admin,
        )
        uid = c.json()["id"]
        r = client.put(
            f"/api/users/{uid}",
            json={"hotel_id": None},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["hotel_id"] is None


# ===========================================================================
# Auth surface exposes hotel_id
# ===========================================================================

class TestAuthMeExposesHotelId:
    def test_me_includes_hotel_id_for_scoped_user(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "A001", "Hotel A")
        user = _make_scoped_user(db_session, "rec_a1", "reception", h1)
        hh = _headers_for(user)
        r = client.get("/api/auth/me", headers=hh)
        assert r.status_code == 200
        assert r.json()["hotel_id"] == h1

    def test_me_hotel_id_is_none_for_global_user(self, headers_admin):
        r = client.get("/api/auth/me", headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["hotel_id"] is None


# ===========================================================================
# Soft-delete + scoping
# ===========================================================================

class TestSoftDeleteScoped:
    def test_deleted_room_in_own_hotel_is_404_and_not_listed(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "SD100", "Hotel Mine")
        room = _make_room(headers_admin, h1, "Z1")
        user = _make_scoped_user(db_session, "rec_sd1", "reception", h1)
        # admin deletes (reception can't)
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        hh = _headers_for(user)
        assert client.get(f"/api/rooms/{room['id']}", headers=hh).status_code == 404
        rows = client.get("/api/rooms", headers=hh).json()
        assert not any(x["id"] == room["id"] for x in rows)