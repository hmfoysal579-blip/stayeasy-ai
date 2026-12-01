"""Step 3.5 — Increment 4 — Restaurant (menu items) API tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from decimal import Decimal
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


def _make_item(headers, hotel_id, name="Burger", **overrides):
    payload = {"hotel_id": hotel_id, "name": name, "price": 9.99}
    payload.update(overrides)
    r = client.post("/api/restaurant/menu-items", json=payload, headers=headers)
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
        username="rs_role", email="rs_role@test.com",
        hashed_password=hash_password("password123"),
        full_name="RS Role", role="restaurant", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def headers_restaurant_role(restaurant_user):
    return _headers_for(restaurant_user)

@pytest.fixture
def maintenance_user(db_session):
    u = User(
        username="rs_maint", email="rs_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="RS Maint", role="maintenance", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def headers_maintenance(maintenance_user):
    return _headers_for(maintenance_user)


# 1-4. Authentication
class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/restaurant/menu-items", json={"hotel_id": 1, "name": "x", "price": 1})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        assert client.get("/api/restaurant/menu-items").status_code == 401

    def test_get_unauthenticated_401(self):
        assert client.get("/api/restaurant/menu-items/1").status_code == 401

    def test_update_unauthenticated_401(self):
        assert client.put("/api/restaurant/menu-items/1", json={"price": 2}).status_code == 401


# 5-8. Create denials
class TestCreateDenied:
    def test_reception_cannot_create_403(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "RD1", "Hotel RD1")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "X", "price": 5},
            headers=headers_reception,
        )
        assert r.status_code == 403

    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "RD2", "Hotel RD2")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "X", "price": 5},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance):
        hid = _make_hotel(headers_admin, "RD3", "Hotel RD3")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "X", "price": 5},
            headers=headers_maintenance,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest):
        hid = _make_hotel(headers_admin, "RD4", "Hotel RD4")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "X", "price": 5},
            headers=headers_guest,
        )
        assert r.status_code == 403


# 9-11. Create grants
class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "RG1", "Hotel RG1")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "Pizza", "price": 12.50, "category": "main"},
            headers=headers_admin,
        )
        assert r.status_code == 201
        assert r.json()["is_available"] is True

    def test_manager_can_create_201(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "RG2", "Hotel RG2")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "Salad", "price": 7.00},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_restaurant_role_can_create_201(self, headers_admin, headers_restaurant_role):
        hid = _make_hotel(headers_admin, "RG3", "Hotel RG3")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "Pasta", "price": 11.00},
            headers=headers_restaurant_role,
        )
        assert r.status_code == 201


# 12-13. View denials
class TestViewDenied:
    def test_reception_cannot_view_403(self, headers_reception):
        assert client.get("/api/restaurant/menu-items", headers=headers_reception).status_code == 403

    def test_housekeeping_cannot_view_403(self, headers_housekeeping):
        assert client.get("/api/restaurant/menu-items", headers=headers_housekeeping).status_code == 403


# 14-19. Create validation
class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": 999999, "name": "X", "price": 5},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_duplicate_name_same_hotel_409(self, headers_admin):
        hid = _make_hotel(headers_admin, "RV1", "Hotel RV1")
        _make_item(headers_admin, hid, "Tea", price=2.00)
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "Tea", "price": 2.50},
            headers=headers_admin,
        )
        assert r.status_code == 409

    def test_same_name_two_hotels_ok(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RV2", "Hotel RV2")
        h2 = _make_hotel(headers_admin, "RV3", "Hotel RV3")
        r1 = client.post("/api/restaurant/menu-items", json={"hotel_id": h1, "name": "Tea", "price": 2}, headers=headers_admin)
        r2 = client.post("/api/restaurant/menu-items", json={"hotel_id": h2, "name": "Tea", "price": 2}, headers=headers_admin)
        assert r1.status_code == 201
        assert r2.status_code == 201

    def test_missing_name_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "RV4", "Hotel RV4")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "price": 5},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_negative_price_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "RV5", "Hotel RV5")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "X", "price": -1},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_invalid_category_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "RV6", "Hotel RV6")
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": hid, "name": "X", "price": 5, "category": "bogus"},
            headers=headers_admin,
        )
        assert r.status_code == 422


# 20-23. Read
class TestRead:
    def test_admin_lists_all(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RR1", "Hotel RR1")
        h2 = _make_hotel(headers_admin, "RR2", "Hotel RR2")
        _make_item(headers_admin, h1, "A")
        _make_item(headers_admin, h2, "B")
        r = client.get("/api/restaurant/menu-items", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {i["hotel_id"] for i in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_lists_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RR3", "Hotel RR3")
        h2 = _make_hotel(headers_admin, "RR4", "Hotel RR4")
        _make_item(headers_admin, h1, "A")
        _make_item(headers_admin, h2, "B")
        rs = _make_scoped_user(db_session, "rr_rs", "restaurant", h1)
        hh = _headers_for(rs)
        r = client.get("/api/restaurant/menu-items", headers=hh)
        assert r.status_code == 200
        assert all(i["hotel_id"] == h1 for i in r.json())

    def test_get_missing_404(self, headers_admin):
        assert client.get("/api/restaurant/menu-items/999999", headers=headers_admin).status_code == 404

    def test_filter_by_category(self, headers_admin):
        hid = _make_hotel(headers_admin, "RR5", "Hotel RR5")
        _make_item(headers_admin, hid, "Soup", category="appetizer")
        _make_item(headers_admin, hid, "Steak", category="main")
        r = client.get("/api/restaurant/menu-items?category=main", headers=headers_admin)
        assert r.status_code == 200
        rows = r.json()
        assert all(i["category"] == "main" for i in rows)
        assert len(rows) >= 1


# 24-26. Update
class TestUpdate:
    def test_admin_updates_price_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "RU1", "Hotel RU1")
        item = _make_item(headers_admin, hid, "X", price=10.00)
        r = client.put(
            f"/api/restaurant/menu-items/{item['id']}",
            json={"price": 15.50},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert Decimal(str(r.json()["price"])) == Decimal("15.50")

    def test_restaurant_role_updates_availability(self, headers_admin, headers_restaurant_role):
        hid = _make_hotel(headers_admin, "RU2", "Hotel RU2")
        item = _make_item(headers_admin, hid, "X")
        r = client.put(
            f"/api/restaurant/menu-items/{item['id']}",
            json={"is_available": False},
            headers=headers_restaurant_role,
        )
        assert r.status_code == 200
        assert r.json()["is_available"] is False

    def test_update_missing_404(self, headers_admin):
        assert client.put(
            "/api/restaurant/menu-items/999999", json={"price": 5}, headers=headers_admin
        ).status_code == 404


# 27-30. Hotel isolation
class TestHotelIsolation:
    def test_scoped_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RI1", "Hotel RI1")
        h2 = _make_hotel(headers_admin, "RI2", "Hotel RI2")
        foreign = _make_item(headers_admin, h2, "X")
        rs = _make_scoped_user(db_session, "ri_rs", "restaurant", h1)
        hh = _headers_for(rs)
        r = client.get(f"/api/restaurant/menu-items/{foreign['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RI3", "Hotel RI3")
        h2 = _make_hotel(headers_admin, "RI4", "Hotel RI4")
        foreign = _make_item(headers_admin, h2, "X")
        rs = _make_scoped_user(db_session, "ri_rs2", "restaurant", h1)
        hh = _headers_for(rs)
        r = client.put(f"/api/restaurant/menu-items/{foreign['id']}", json={"price": 1}, headers=hh)
        assert r.status_code == 404

    def test_scoped_create_for_foreign_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RI5", "Hotel RI5")
        h2 = _make_hotel(headers_admin, "RI6", "Hotel RI6")
        rs = _make_scoped_user(db_session, "ri_rs3", "restaurant", h1)
        hh = _headers_for(rs)
        r = client.post(
            "/api/restaurant/menu-items",
            json={"hotel_id": h2, "name": "X", "price": 5},
            headers=hh,
        )
        assert r.status_code == 404

    def test_scoped_query_param_ignored(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RI7", "Hotel RI7")
        h2 = _make_hotel(headers_admin, "RI8", "Hotel RI8")
        _make_item(headers_admin, h1, "A")
        _make_item(headers_admin, h2, "B")
        rs = _make_scoped_user(db_session, "ri_rs4", "restaurant", h1)
        hh = _headers_for(rs)
        r = client.get(f"/api/restaurant/menu-items?hotel_id={h2}", headers=hh)
        assert r.status_code == 200
        assert all(i["hotel_id"] == h1 for i in r.json())


# 31-32. Response safety
class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "RS1", "Hotel RS1")
        item = _make_item(headers_admin, hid, "X")
        for f in (
            "id", "hotel_id", "name", "description", "category",
            "price", "currency", "is_available", "created_at", "updated_at",
        ):
            assert f in item, f"missing: {f}"

    def test_response_no_unexpected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "RS2", "Hotel RS2")
        item = _make_item(headers_admin, hid, "X")
        for bad in ("password", "hashed_password", "token", "secret", "hotel"):
            assert bad not in item


# 33-34. Update validation
class TestUpdateValidation:
    def test_negative_price_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "RUV1", "Hotel RUV1")
        item = _make_item(headers_admin, hid, "X")
        r = client.put(
            f"/api/restaurant/menu-items/{item['id']}",
            json={"price": -1},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_duplicate_name_on_update_409(self, headers_admin):
        hid = _make_hotel(headers_admin, "RUV2", "Hotel RUV2")
        _make_item(headers_admin, hid, "ItemA")
        b = _make_item(headers_admin, hid, "ItemB")
        r = client.put(
            f"/api/restaurant/menu-items/{b['id']}",
            json={"name": "ItemA"},
            headers=headers_admin,
        )
        assert r.status_code == 409