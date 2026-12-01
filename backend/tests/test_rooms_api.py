"""Room API tests"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.database.models.user import User
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


@pytest.fixture
def maintenance_user(db_session):
    user = User(
        username="test_maintenance",
        email="maintenance@test.com",
        hashed_password=hash_password("password123"),
        full_name="Test Maintenance",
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
        username="test_restaurant",
        email="restaurant@test.com",
        hashed_password=hash_password("password123"),
        full_name="Test Restaurant",
        role="restaurant",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def headers_maintenance(maintenance_user):
    token = create_access_token(data={"sub": str(maintenance_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def headers_restaurant(restaurant_user):
    token = create_access_token(data={"sub": str(restaurant_user.id)})
    return {"Authorization": f"Bearer {token}"}


def _make_hotel(headers, code="HTL001", name="Test Hotel"):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _room_payload(hotel_id, room_number="101", **overrides):
    payload = {
        "hotel_id": hotel_id,
        "room_number": room_number,
        "room_type": "Standard",
        "capacity": 2,
        "base_price": 100.00,
    }
    payload.update(overrides)
    return payload


class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/rooms", json=_room_payload(1))
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_list_unauthenticated_401(self):
        r = client.get("/api/rooms")
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_get_unauthenticated_401(self):
        r = client.get("/api/rooms/1")
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_update_unauthenticated_401(self):
        r = client.put("/api/rooms/1", json={"capacity": 3})
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_delete_unauthenticated_401(self):
        r = client.delete("/api/rooms/1")
        assert r.status_code == status.HTTP_401_UNAUTHORIZED


class TestCreate:
    def test_admin_creates_201(self, headers_admin):
        hid = _make_hotel(headers_admin, code="C001")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin)
        assert r.status_code == status.HTTP_201_CREATED
        assert r.json()["room_number"] == "101"

    def test_manager_creates_201(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, code="C002")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_manager)
        assert r.status_code == status.HTTP_201_CREATED

    def test_reception_cannot_create_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, code="C003")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_reception)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, code="C004")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_housekeeping)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, code="C005")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_maintenance)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant):
        hid = _make_hotel(headers_admin, code="C006")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_restaurant)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_guest_cannot_create_403(self, headers_admin, headers_guest):
        hid = _make_hotel(headers_admin, code="C007")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_guest)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_valid_existing_hotel_201(self, headers_admin):
        hid = _make_hotel(headers_admin, code="C008")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin)
        assert r.status_code == status.HTTP_201_CREATED
        assert r.json()["hotel_id"] == hid

    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post("/api/rooms", json=_room_payload(999999), headers=headers_admin)
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_duplicate_room_number_same_hotel_409(self, headers_admin):
        hid = _make_hotel(headers_admin, code="C009")
        r1 = client.post("/api/rooms", json=_room_payload(hid, "101"), headers=headers_admin)
        assert r1.status_code == 201
        r2 = client.post("/api/rooms", json=_room_payload(hid, "101"), headers=headers_admin)
        assert r2.status_code == status.HTTP_409_CONFLICT

    def test_same_room_number_two_hotels_ok(self, headers_admin):
        hid1 = _make_hotel(headers_admin, code="C010A", name="Hotel A")
        hid2 = _make_hotel(headers_admin, code="C010B", name="Hotel B")
        r1 = client.post("/api/rooms", json=_room_payload(hid1, "101"), headers=headers_admin)
        r2 = client.post("/api/rooms", json=_room_payload(hid2, "101"), headers=headers_admin)
        assert r1.status_code == 201
        assert r2.status_code == 201

    def test_capacity_zero_422(self, headers_admin):
        hid = _make_hotel(headers_admin, code="C011")
        r = client.post("/api/rooms", json=_room_payload(hid, capacity=0), headers=headers_admin)
        assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_negative_base_price_422(self, headers_admin):
        hid = _make_hotel(headers_admin, code="C012")
        r = client.post("/api/rooms", json=_room_payload(hid, base_price=-5), headers=headers_admin)
        assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_invalid_status_422(self, headers_admin):
        hid = _make_hotel(headers_admin, code="C013")
        r = client.post("/api/rooms", json=_room_payload(hid, status="bogus"), headers=headers_admin)
        assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestRead:
    def test_admin_can_list_200(self, headers_admin):
        hid = _make_hotel(headers_admin, code="R001")
        client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin)
        r = client.get("/api/rooms", headers=headers_admin)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_manager_can_list_200(self, headers_manager):
        r = client.get("/api/rooms", headers=headers_manager)
        assert r.status_code == 200

    def test_reception_can_list_200(self, headers_reception):
        r = client.get("/api/rooms", headers=headers_reception)
        assert r.status_code == 200

    def test_housekeeping_can_list_200(self, headers_housekeeping):
        r = client.get("/api/rooms", headers=headers_housekeeping)
        assert r.status_code == 200

    def test_maintenance_can_list_200(self, headers_maintenance):
        r = client.get("/api/rooms", headers=headers_maintenance)
        assert r.status_code == 200

    def test_restaurant_cannot_list_403(self, headers_restaurant):
        r = client.get("/api/rooms", headers=headers_restaurant)
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_guest_can_list_per_current_mapping_200(self, headers_guest):
        r = client.get("/api/rooms", headers=headers_guest)
        assert r.status_code == 200

    def test_admin_can_get_one_200(self, headers_admin):
        hid = _make_hotel(headers_admin, code="R002")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.get(f"/api/rooms/{rid}", headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["id"] == rid

    def test_manager_can_get_one_200(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, code="R003")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.get(f"/api/rooms/{rid}", headers=headers_manager)
        assert r.status_code == 200

    def test_reception_can_get_one_200(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, code="R004")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.get(f"/api/rooms/{rid}", headers=headers_reception)
        assert r.status_code == 200

    def test_missing_room_404(self, headers_admin):
        r = client.get("/api/rooms/999999", headers=headers_admin)
        assert r.status_code == status.HTTP_404_NOT_FOUND


class TestUpdate:
    def test_admin_update_200(self, headers_admin):
        hid = _make_hotel(headers_admin, code="U001")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"room_type": "Deluxe"}, headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["room_type"] == "Deluxe"

    def test_manager_update_200(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, code="U002")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"capacity": 4}, headers=headers_manager)
        assert r.status_code == 200

    def test_reception_cannot_update_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, code="U003")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"capacity": 4}, headers=headers_reception)
        assert r.status_code == 403

    def test_housekeeping_cannot_update_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, code="U004")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"capacity": 4}, headers=headers_housekeeping)
        assert r.status_code == 403

    def test_maintenance_cannot_update_403(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, code="U005")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"capacity": 4}, headers=headers_maintenance)
        assert r.status_code == 403

    def test_valid_status_change_200(self, headers_admin):
        hid = _make_hotel(headers_admin, code="U006")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"status": "occupied"}, headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["status"] == "occupied"

    def test_capacity_zero_422(self, headers_admin):
        hid = _make_hotel(headers_admin, code="U007")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"capacity": 0}, headers=headers_admin)
        assert r.status_code == 422

    def test_negative_base_price_422(self, headers_admin):
        hid = _make_hotel(headers_admin, code="U008")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.put(f"/api/rooms/{rid}", json={"base_price": -1}, headers=headers_admin)
        assert r.status_code == 422

    def test_duplicate_room_number_409(self, headers_admin):
        hid = _make_hotel(headers_admin, code="U009")
        client.post("/api/rooms", json=_room_payload(hid, "101"), headers=headers_admin)
        rid2 = client.post(
            "/api/rooms", json=_room_payload(hid, "102"), headers=headers_admin
        ).json()["id"]
        r = client.put(f"/api/rooms/{rid2}", json={"room_number": "101"}, headers=headers_admin)
        assert r.status_code == status.HTTP_409_CONFLICT

    def test_missing_room_404(self, headers_admin):
        r = client.put("/api/rooms/999999", json={"capacity": 3}, headers=headers_admin)
        assert r.status_code == 404


class TestDelete:
    def test_admin_deactivates_200(self, headers_admin, db_session):
        hid = _make_hotel(headers_admin, code="D001")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.delete(f"/api/rooms/{rid}", headers=headers_admin)
        assert r.status_code == 200
        row = db_session.query(Room).filter(Room.id == rid).first()
        assert row is not None
        assert row.is_active is False

    def test_manager_cannot_delete_403(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, code="D002")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.delete(f"/api/rooms/{rid}", headers=headers_manager)
        assert r.status_code == 403

    def test_reception_cannot_delete_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, code="D003")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.delete(f"/api/rooms/{rid}", headers=headers_reception)
        assert r.status_code == 403

    def test_housekeeping_cannot_delete_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, code="D004")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.delete(f"/api/rooms/{rid}", headers=headers_housekeeping)
        assert r.status_code == 403

    def test_maintenance_cannot_delete_403(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, code="D005")
        rid = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin).json()["id"]
        r = client.delete(f"/api/rooms/{rid}", headers=headers_maintenance)
        assert r.status_code == 403

    def test_missing_room_404(self, headers_admin):
        r = client.delete("/api/rooms/999999", headers=headers_admin)
        assert r.status_code == 404


class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, code="S001")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin)
        data = r.json()
        for f in (
            "id", "hotel_id", "room_number", "room_type", "capacity",
            "floor", "base_price", "description", "currency",
            "status", "is_active", "created_at", "updated_at",
        ):
            assert f in data, f"missing field: {f}"

    def test_response_no_sensitive_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, code="S002")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin)
        data = r.json()
        for bad in ("password", "hashed_password", "token", "secret"):
            assert bad not in data

    def test_hotel_id_returned_correctly(self, headers_admin):
        hid = _make_hotel(headers_admin, code="S003")
        r = client.post("/api/rooms", json=_room_payload(hid), headers=headers_admin)
        assert r.json()["hotel_id"] == hid

    def test_status_and_is_active_returned(self, headers_admin):
        hid = _make_hotel(headers_admin, code="S004")
        r = client.post("/api/rooms", json=_room_payload(hid, status="maintenance"), headers=headers_admin)
        assert r.json()["status"] == "maintenance"
        assert r.json()["is_active"] is True
