"""Focused Room API security and authorization tests for Step 3.2-C.

Deliberately avoids duplicating coverage that already exists in
test_rooms_api.py (401 unauthenticated, 403 wrong-permission, 422 invalid
input, 404 missing IDs on basic get). This file focuses on:
  1. Hotel isolation (correct hotel_id association, filter behavior).
  2. Soft-delete safety (deleted rooms cannot be read or mutated).
  3. Guest-role policy documentation.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.database.models.room import Room
from .conftest import client


def _make_hotel(headers, code, name):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_room(headers, hotel_id, room_number="101", **overrides):
    payload = {
        "hotel_id": hotel_id,
        "room_number": room_number,
        "room_type": "Standard",
        "capacity": 2,
        "base_price": 100.00,
    }
    payload.update(overrides)
    r = client.post("/api/rooms", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ===========================================================================
# Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_room_hotel_id_matches_creation_hotel(self, headers_admin):
        h1 = _make_hotel(headers_admin, "ISO001", "Hotel One")
        h2 = _make_hotel(headers_admin, "ISO002", "Hotel Two")
        room_a = _make_room(headers_admin, h1, "101")
        room_b = _make_room(headers_admin, h2, "101")
        assert room_a["hotel_id"] == h1
        assert room_b["hotel_id"] == h2
        assert room_a["id"] != room_b["id"]

    def test_list_filtered_by_hotel_id_does_not_leak_other_hotels(self, headers_admin):
        h1 = _make_hotel(headers_admin, "ISO003", "Hotel Three")
        h2 = _make_hotel(headers_admin, "ISO004", "Hotel Four")
        _make_room(headers_admin, h1, "201")
        _make_room(headers_admin, h2, "202")

        r = client.get(f"/api/rooms?hotel_id={h1}", headers=headers_admin)
        assert r.status_code == 200
        data = r.json()
        assert all(room["hotel_id"] == h1 for room in data)
        assert not any(room["hotel_id"] == h2 for room in data)

    def test_list_without_filter_returns_rooms_from_all_hotels(self, headers_admin):
        h1 = _make_hotel(headers_admin, "ISO005", "Hotel Five")
        h2 = _make_hotel(headers_admin, "ISO006", "Hotel Six")
        _make_room(headers_admin, h1, "301")
        _make_room(headers_admin, h2, "302")

        r = client.get("/api/rooms", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {room["hotel_id"] for room in r.json()}
        assert h1 in hotel_ids
        assert h2 in hotel_ids

    def test_get_by_id_returns_correct_hotel_id(self, headers_admin):
        h1 = _make_hotel(headers_admin, "ISO007", "Hotel Seven")
        room = _make_room(headers_admin, h1, "401")
        r = client.get(f"/api/rooms/{room['id']}", headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["hotel_id"] == h1

    def test_duplicate_number_across_hotels_is_allowed(self, headers_admin):
        h1 = _make_hotel(headers_admin, "ISO008", "Hotel Eight")
        h2 = _make_hotel(headers_admin, "ISO009", "Hotel Nine")
        r1 = client.post(
            "/api/rooms",
            json={"hotel_id": h1, "room_number": "501", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=headers_admin,
        )
        r2 = client.post(
            "/api/rooms",
            json={"hotel_id": h2, "room_number": "501", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=headers_admin,
        )
        assert r1.status_code == 201
        assert r2.status_code == 201

    def test_duplicate_number_within_same_hotel_is_blocked(self, headers_admin):
        h = _make_hotel(headers_admin, "ISO010", "Hotel Ten")
        r1 = client.post(
            "/api/rooms",
            json={"hotel_id": h, "room_number": "601", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=headers_admin,
        )
        r2 = client.post(
            "/api/rooms",
            json={"hotel_id": h, "room_number": "601", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=headers_admin,
        )
        assert r1.status_code == 201
        assert r2.status_code == status.HTTP_409_CONFLICT

    def test_cannot_move_room_between_hotels_via_update(self, headers_admin):
        """room.hotel_id cannot be changed after creation."""
        h1 = _make_hotel(headers_admin, "ISO011", "Hotel Eleven")
        h2 = _make_hotel(headers_admin, "ISO012", "Hotel Twelve")
        room = _make_room(headers_admin, h1, "701")

        r = client.put(
            f"/api/rooms/{room['id']}",
            json={"hotel_id": h2, "room_number": "702"},
            headers=headers_admin,
        )
        # Extra field may be ignored (200) or rejected (422). Either way the
        # room must remain attached to h1.
        assert r.status_code in (200, 422)
        check = client.get(f"/api/rooms/{room['id']}", headers=headers_admin).json()
        assert check["hotel_id"] == h1


# ===========================================================================
# Soft-delete safety
# ===========================================================================

class TestSoftDeleteSafety:
    def test_deleted_room_not_visible_in_list(self, headers_admin):
        h = _make_hotel(headers_admin, "SD001", "Hotel SD1")
        room = _make_room(headers_admin, h, "801")
        r = client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)
        assert r.status_code == 200

        r = client.get("/api/rooms", headers=headers_admin)
        assert r.status_code == 200
        assert not any(x["id"] == room["id"] for x in r.json())

    def test_deleted_room_not_visible_via_get(self, headers_admin):
        h = _make_hotel(headers_admin, "SD002", "Hotel SD2")
        room = _make_room(headers_admin, h, "802")
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        r = client.get(f"/api/rooms/{room['id']}", headers=headers_admin)
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_deleted_room_row_still_exists_in_db(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "SD003", "Hotel SD3")
        room = _make_room(headers_admin, h, "803")
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        row = db_session.query(Room).filter(Room.id == room["id"]).first()
        assert row is not None
        assert row.is_active is False

    def test_deleted_room_filtered_by_hotel_id_does_not_show(self, headers_admin):
        h1 = _make_hotel(headers_admin, "SD004", "Hotel SD4")
        room = _make_room(headers_admin, h1, "804")
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        r = client.get(f"/api/rooms?hotel_id={h1}", headers=headers_admin)
        assert r.status_code == 200
        assert not any(x["id"] == room["id"] for x in r.json())

    def test_cannot_update_deleted_room(self, headers_admin):
        """A user with only room.update must not be able to undelete."""
        h = _make_hotel(headers_admin, "SD005", "Hotel SD5")
        room = _make_room(headers_admin, h, "805")
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        r = client.put(
            f"/api/rooms/{room['id']}",
            json={"is_active": True, "room_type": "Should Not Work"},
            headers=headers_admin,
        )
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_cannot_undelete_via_update(self, headers_admin, db_session):
        h = _make_hotel(headers_admin, "SD006", "Hotel SD6")
        room = _make_room(headers_admin, h, "806")
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        client.put(
            f"/api/rooms/{room['id']}",
            json={"is_active": True},
            headers=headers_admin,
        )
        row = db_session.query(Room).filter(Room.id == room["id"]).first()
        assert row.is_active is False

    def test_delete_already_deleted_returns_404(self, headers_admin):
        h = _make_hotel(headers_admin, "SD007", "Hotel SD7")
        room = _make_room(headers_admin, h, "807")
        client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)

        r = client.delete(f"/api/rooms/{room['id']}", headers=headers_admin)
        assert r.status_code == status.HTTP_404_NOT_FOUND


# ===========================================================================
# Guest role policy documentation
# ===========================================================================

class TestGuestRolePolicy:
    """Documents the current (unresolved) guest room.view policy.

    The historical Step 3.2-B spec expected guest -> 403 on room list.
    The current ROLE_PERMISSIONS grants guest room.view, so guest can list
    and read rooms. This is a policy decision, not a bug in Step 3.2-C.
    """

    def test_guest_can_list_rooms_today(self, headers_guest):
        r = client.get("/api/rooms", headers=headers_guest)
        assert r.status_code == 200

    def test_guest_cannot_create_rooms(self, headers_admin, headers_guest):
        h = _make_hotel(headers_admin, "GP001", "Hotel GP1")
        r = client.post(
            "/api/rooms",
            json={"hotel_id": h, "room_number": "901", "room_type": "Std",
                  "capacity": 2, "base_price": 50},
            headers=headers_guest,
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_guest_cannot_update_rooms(self, headers_admin, headers_guest):
        h = _make_hotel(headers_admin, "GP002", "Hotel GP2")
        room = _make_room(headers_admin, h, "902")
        r = client.put(f"/api/rooms/{room['id']}", json={"capacity": 3}, headers=headers_guest)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_guest_cannot_delete_rooms(self, headers_admin, headers_guest):
        h = _make_hotel(headers_admin, "GP003", "Hotel GP3")
        room = _make_room(headers_admin, h, "903")
        r = client.delete(f"/api/rooms/{room['id']}", headers=headers_guest)
        assert r.status_code == status.HTTP_403_FORBIDDEN
