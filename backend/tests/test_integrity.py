"""Step 3.2-E integrity tests.

Covers the four coverage gaps confirmed in Phase A:
  1. POST /api/auth/login (never tested before).
  2. GET /api/users (never tested before).
  3. DELETE /api/users/{id} (never tested before).
  4. Assigning an inactive hotel to a user (never tested before).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.database.models.user import User
from .conftest import client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hotel(headers, code, name):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _create_user_via_api(headers, username, role, hotel_id=None, password="Password123!"):
    payload = {
        "username": username,
        "email": f"{username}@example.com",
        "password": password,
        "full_name": username,
        "role": role,
    }
    if hotel_id is not None:
        payload["hotel_id"] = hotel_id
    return client.post("/api/users", json=payload, headers=headers)


# ===========================================================================
# Gap 1 — Login endpoint
# ===========================================================================

class TestLogin:
    def test_login_global_user_exposes_hotel_id_null(self, headers_admin):
        """Admin (global) logs in successfully; hotel_id key exists and is null."""
        r = client.post(
            "/api/auth/login",
            json={"username": "test_admin", "password": "password123"},
        )
        assert r.status_code == status.HTTP_200_OK
        body = r.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"
        assert "user" in body
        assert "hotel_id" in body["user"]
        assert body["user"]["hotel_id"] is None

    def test_login_scoped_user_exposes_hotel_id_value(self, headers_admin):
        """Scoped user logs in; hotel_id is the assigned value."""
        h1 = _make_hotel(headers_admin, "LG001", "Hotel Login")
        c = _create_user_via_api(headers_admin, "login_scoped", role="reception", hotel_id=h1)
        assert c.status_code == 201, c.text

        r = client.post(
            "/api/auth/login",
            json={"username": "login_scoped", "password": "Password123!"},
        )
        assert r.status_code == status.HTTP_200_OK
        body = r.json()
        assert body["user"]["hotel_id"] == h1

    def test_login_wrong_password_returns_401(self, headers_admin):
        r = client.post(
            "/api/auth/login",
            json={"username": "test_admin", "password": "wrong_password"},
        )
        assert r.status_code == status.HTTP_401_UNAUTHORIZED


# ===========================================================================
# Gap 2 — List users
# ===========================================================================

class TestListUsers:
    def test_list_users_returns_hotel_id(self, headers_admin):
        r = client.get("/api/users", headers=headers_admin)
        assert r.status_code == status.HTTP_200_OK
        body = r.json()
        assert "users" in body
        assert "count" in body
        assert body["count"] == len(body["users"])
        assert body["count"] >= 1
        for u in body["users"]:
            assert "hotel_id" in u


# ===========================================================================
# Gap 3 — Deactivate user
# ===========================================================================

class TestDeleteUser:
    def test_delete_user_deactivates(self, headers_admin, db_session):
        # Step 11.6: non-admin users must be hotel-scoped. Create a hotel first.
        h1 = _make_hotel(headers_admin, "DELH01", "Hotel for Delete Test")
        c = _create_user_via_api(headers_admin, "to_delete", role="guest", hotel_id=h1)
        assert c.status_code == 201, c.text
        uid = c.json()["id"]

        r = client.delete(f"/api/users/{uid}", headers=headers_admin)
        assert r.status_code == status.HTTP_204_NO_CONTENT

        # Confirm soft-delete semantics in the DB.
        row = db_session.query(User).filter(User.id == uid).first()
        assert row is not None
        assert row.is_active is False


# ===========================================================================
# Gap 4 — Assign inactive hotel to user
# ===========================================================================

class TestInactiveHotelAssignment:
    def test_assign_inactive_hotel_returns_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "INACT001", "Hotel Inactive")
        r = client.delete(f"/api/hotels/{h1}", headers=headers_admin)
        assert r.status_code == status.HTTP_200_OK

        c = _create_user_via_api(
            headers_admin, "inactive_hotel_user", role="reception", hotel_id=h1
        )
        assert c.status_code == status.HTTP_404_NOT_FOUND
