"""Step 3.5 — Increment 6 — Room Service API tests."""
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hotel(headers, code, name):
    r = client.post("/api/hotels", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_guest(headers, hotel_id, first_name="Test", last_name="Guest"):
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


def _make_menu_item(headers, hotel_id, name, price=10.00, currency="USD"):
    r = client.post(
        "/api/restaurant/menu-items",
        json={
            "hotel_id": hotel_id,
            "name": name,
            "price": price,
            "category": "main",
            "currency": currency,
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_order(headers, hotel_id, guest_id, room_id, items, notes=None):
    payload = {
        "hotel_id": hotel_id,
        "guest_id": guest_id,
        "room_id": room_id,
        "items": [{"menu_item_id": mid, "quantity": qty} for mid, qty in items],
    }
    if notes is not None:
        payload["notes"] = notes
    r = client.post("/api/room-service/orders", json=payload, headers=headers)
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
        username="rsvc_maint", email="rsvc_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="RSvc Maint", role="maintenance", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def restaurant_user(db_session):
    u = User(
        username="rsvc_rest", email="rsvc_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="RSvc Rest", role="restaurant", is_active=True,
    )
    db_session.add(u); db_session.commit(); db_session.refresh(u)
    return u


@pytest.fixture
def headers_maintenance(maintenance_user):
    return _headers_for(maintenance_user)


@pytest.fixture
def headers_restaurant_role(restaurant_user):
    return _headers_for(restaurant_user)


# ===========================================================================
# 1-4. Authentication
# ===========================================================================

class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/room-service/orders", json={})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        assert client.get("/api/room-service/orders").status_code == 401

    def test_get_unauthenticated_401(self):
        assert client.get("/api/room-service/orders/1").status_code == 401

    def test_update_status_unauthenticated_401(self):
        assert client.put("/api/room-service/orders/1/status", json={"status": "preparing"}).status_code == 401


# ===========================================================================
# 5-8. Create permission denials (restaurant cannot create; non-Ops roles cannot)
# ===========================================================================

class TestCreateDenied:
    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant_role, db_session):
        h = _make_hotel(headers_admin, "RSC-D1", "Hotel D1")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_restaurant_role,
        )
        assert r.status_code == 403

    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping, db_session):
        h = _make_hotel(headers_admin, "RSC-D2", "Hotel D2")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_housekeeping,
        )
        assert r.status_code == 403

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance, db_session):
        h = _make_hotel(headers_admin, "RSC-D3", "Hotel D3")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_maintenance,
        )
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest, db_session):
        h = _make_hotel(headers_admin, "RSC-D4", "Hotel D4")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_guest,
        )
        assert r.status_code == 403


# ===========================================================================
# 9-11. Create permission grants
# ===========================================================================

class TestCreateGranted:
    def test_admin_can_create_201(self, headers_admin):
        h = _make_hotel(headers_admin, "RSC-G1", "Hotel G1")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger", price=10.00)
        order = _make_order(headers_admin, h, g, rm, [(mi, 2)])
        assert order["status"] == "pending"
        assert Decimal(str(order["total_amount"])) == Decimal("20.00")

    def test_manager_can_create_201(self, headers_admin, headers_manager):
        h = _make_hotel(headers_admin, "RSC-G2", "Hotel G2")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_manager,
        )
        assert r.status_code == 201

    def test_reception_can_create_201(self, headers_admin, headers_reception):
        h = _make_hotel(headers_admin, "RSC-G3", "Hotel G3")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_reception,
        )
        assert r.status_code == 201


# ===========================================================================
# 12-13. View permissions (reception and restaurant can list)
# ===========================================================================

class TestViewPermissions:
    def test_reception_can_list_orders_200(self, headers_reception):
        r = client.get("/api/room-service/orders", headers=headers_reception)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_restaurant_can_list_orders_200(self, headers_restaurant_role):
        r = client.get("/api/room-service/orders", headers=headers_restaurant_role)
        assert r.status_code == 200
        assert isinstance(r.json(), list)


# ===========================================================================
# 14-25. Create validation
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": 999999, "guest_id": 1, "room_id": 1,
                  "items": [{"menu_item_id": 1, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_guest_404(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV1", "Hotel V1")
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": 999999, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_room_404(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV2", "Hotel V2")
        g = _make_guest(headers_admin, h)
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": 999999,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_guest_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RSV3", "Hotel V3")
        h2 = _make_hotel(headers_admin, "RSV4", "Hotel V4")
        g2 = _make_guest(headers_admin, h2)
        rm = _make_room(headers_admin, h1, "101")
        mi = _make_menu_item(headers_admin, h1, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h1, "guest_id": g2, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_room_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RSV5", "Hotel V5")
        h2 = _make_hotel(headers_admin, "RSV6", "Hotel V6")
        g = _make_guest(headers_admin, h1)
        rm2 = _make_room(headers_admin, h2, "201")
        mi = _make_menu_item(headers_admin, h1, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h1, "guest_id": g, "room_id": rm2,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_menu_item_404(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV7", "Hotel V7")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": 999999, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_menu_item_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RSV8", "Hotel V8")
        h2 = _make_hotel(headers_admin, "RSV9", "Hotel V9")
        g = _make_guest(headers_admin, h1)
        rm = _make_room(headers_admin, h1, "101")
        mi2 = _make_menu_item(headers_admin, h2, "Foreign")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h1, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi2, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_unavailable_menu_item_404(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV10", "Hotel V10")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        # Mark unavailable
        client.put(f"/api/restaurant/menu-items/{mi}", json={"is_available": False}, headers=headers_admin)
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_empty_items_422(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV11", "Hotel V11")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm, "items": []},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_quantity_zero_422(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV12", "Hotel V12")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 0}]},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_duplicate_menu_item_in_items_400(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV13", "Hotel V13")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi, "quantity": 1},
                            {"menu_item_id": mi, "quantity": 2}]},
            headers=headers_admin,
        )
        assert r.status_code == 400

    def test_mixed_currency_400(self, headers_admin):
        h = _make_hotel(headers_admin, "RSV14", "Hotel V14")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi_usd = _make_menu_item(headers_admin, h, "Burger USD", price=10.00, currency="USD")
        mi_eur = _make_menu_item(headers_admin, h, "Pizza EUR", price=12.00, currency="EUR")
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h, "guest_id": g, "room_id": rm,
                  "items": [{"menu_item_id": mi_usd, "quantity": 1},
                            {"menu_item_id": mi_eur, "quantity": 1}]},
            headers=headers_admin,
        )
        assert r.status_code == 400


# ===========================================================================
# 26-29. Read
# ===========================================================================

class TestRead:
    def test_admin_lists_all(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RSR1", "Hotel R1")
        h2 = _make_hotel(headers_admin, "RSR2", "Hotel R2")
        g1 = _make_guest(headers_admin, h1)
        g2 = _make_guest(headers_admin, h2)
        rm1 = _make_room(headers_admin, h1, "101")
        rm2 = _make_room(headers_admin, h2, "101")
        mi1 = _make_menu_item(headers_admin, h1, "A")
        mi2 = _make_menu_item(headers_admin, h2, "B")
        _make_order(headers_admin, h1, g1, rm1, [(mi1, 1)])
        _make_order(headers_admin, h2, g2, rm2, [(mi2, 1)])
        r = client.get("/api/room-service/orders", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {o["hotel_id"] for o in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_lists_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RSR3", "Hotel R3")
        h2 = _make_hotel(headers_admin, "RSR4", "Hotel R4")
        g1 = _make_guest(headers_admin, h1)
        g2 = _make_guest(headers_admin, h2)
        rm1 = _make_room(headers_admin, h1, "101")
        rm2 = _make_room(headers_admin, h2, "101")
        mi1 = _make_menu_item(headers_admin, h1, "A")
        mi2 = _make_menu_item(headers_admin, h2, "B")
        _make_order(headers_admin, h1, g1, rm1, [(mi1, 1)])
        _make_order(headers_admin, h2, g2, rm2, [(mi2, 1)])
        rec = _make_scoped_user(db_session, "rsr3_rec", "reception", h1)
        r = client.get("/api/room-service/orders", headers=_headers_for(rec))
        assert r.status_code == 200
        assert all(o["hotel_id"] == h1 for o in r.json())

    def test_get_missing_404(self, headers_admin):
        assert client.get("/api/room-service/orders/999999", headers=headers_admin).status_code == 404

    def test_get_one_200(self, headers_admin):
        h = _make_hotel(headers_admin, "RSR5", "Hotel R5")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        r = client.get(f"/api/room-service/orders/{order['id']}", headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["id"] == order["id"]


# ===========================================================================
# 30-35. Status lifecycle
# ===========================================================================

class TestStatusLifecycle:
    def test_pending_to_preparing_200(self, headers_admin):
        h = _make_hotel(headers_admin, "RSS1", "Hotel S1")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "preparing"}, headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["status"] == "preparing"

    def test_preparing_to_delivered_200(self, headers_admin):
        h = _make_hotel(headers_admin, "RSS2", "Hotel S2")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        client.put(f"/api/room-service/orders/{order['id']}/status",
                   json={"status": "preparing"}, headers=headers_admin)
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "delivered"}, headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["status"] == "delivered"

    def test_pending_to_cancelled_200(self, headers_admin):
        h = _make_hotel(headers_admin, "RSS3", "Hotel S3")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "cancelled"}, headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["status"] == "cancelled"

    def test_preparing_to_cancelled_200(self, headers_admin):
        h = _make_hotel(headers_admin, "RSS4", "Hotel S4")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        client.put(f"/api/room-service/orders/{order['id']}/status",
                   json={"status": "preparing"}, headers=headers_admin)
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "cancelled"}, headers=headers_admin)
        assert r.status_code == 200

    def test_delivered_terminal_400(self, headers_admin):
        h = _make_hotel(headers_admin, "RSS5", "Hotel S5")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        client.put(f"/api/room-service/orders/{order['id']}/status",
                   json={"status": "preparing"}, headers=headers_admin)
        client.put(f"/api/room-service/orders/{order['id']}/status",
                   json={"status": "delivered"}, headers=headers_admin)
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "preparing"}, headers=headers_admin)
        assert r.status_code == 400

    def test_cancelled_terminal_400(self, headers_admin):
        h = _make_hotel(headers_admin, "RSS6", "Hotel S6")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        client.put(f"/api/room-service/orders/{order['id']}/status",
                   json={"status": "cancelled"}, headers=headers_admin)
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "preparing"}, headers=headers_admin)
        assert r.status_code == 400


# ===========================================================================
# 36-38. Update permission enforcement
# ===========================================================================

class TestUpdatePermissions:
    def test_reception_cannot_update_status_403(self, headers_admin, headers_reception):
        h = _make_hotel(headers_admin, "RSU1", "Hotel U1")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "preparing"}, headers=headers_reception)
        assert r.status_code == 403

    def test_restaurant_can_update_status_200(self, headers_admin, headers_restaurant_role):
        h = _make_hotel(headers_admin, "RSU2", "Hotel U2")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "preparing"}, headers=headers_restaurant_role)
        assert r.status_code == 200
        assert r.json()["status"] == "preparing"

    def test_admin_can_update_status_200(self, headers_admin):
        h = _make_hotel(headers_admin, "RSU3", "Hotel U3")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        r = client.put(f"/api/room-service/orders/{order['id']}/status",
                       json={"status": "preparing"}, headers=headers_admin)
        assert r.status_code == 200


# ===========================================================================
# 39-42. Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RSI1", "Hotel I1")
        h2 = _make_hotel(headers_admin, "RSI2", "Hotel I2")
        g2 = _make_guest(headers_admin, h2)
        rm2 = _make_room(headers_admin, h2, "101")
        mi2 = _make_menu_item(headers_admin, h2, "Burger")
        foreign = _make_order(headers_admin, h2, g2, rm2, [(mi2, 1)])
        rec = _make_scoped_user(db_session, "rsi1_rec", "reception", h1)
        r = client.get(f"/api/room-service/orders/{foreign['id']}", headers=_headers_for(rec))
        assert r.status_code == 404

    def test_scoped_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RSI3", "Hotel I3")
        h2 = _make_hotel(headers_admin, "RSI4", "Hotel I4")
        g2 = _make_guest(headers_admin, h2)
        rm2 = _make_room(headers_admin, h2, "101")
        mi2 = _make_menu_item(headers_admin, h2, "Burger")
        foreign = _make_order(headers_admin, h2, g2, rm2, [(mi2, 1)])
        adm = _make_scoped_user(db_session, "rsi3_adm", "admin", h1)
        r = client.put(f"/api/room-service/orders/{foreign['id']}/status",
                       json={"status": "preparing"}, headers=_headers_for(adm))
        assert r.status_code == 404

    def test_scoped_create_foreign_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RSI5", "Hotel I5")
        h2 = _make_hotel(headers_admin, "RSI6", "Hotel I6")
        g2 = _make_guest(headers_admin, h2)
        rm2 = _make_room(headers_admin, h2, "101")
        mi2 = _make_menu_item(headers_admin, h2, "Burger")
        rec = _make_scoped_user(db_session, "rsi5_rec", "reception", h1)
        r = client.post(
            "/api/room-service/orders",
            json={"hotel_id": h2, "guest_id": g2, "room_id": rm2,
                  "items": [{"menu_item_id": mi2, "quantity": 1}]},
            headers=_headers_for(rec),
        )
        assert r.status_code == 404

    def test_scoped_query_param_ignored(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RSI7", "Hotel I7")
        h2 = _make_hotel(headers_admin, "RSI8", "Hotel I8")
        g1 = _make_guest(headers_admin, h1)
        g2 = _make_guest(headers_admin, h2)
        rm1 = _make_room(headers_admin, h1, "101")
        rm2 = _make_room(headers_admin, h2, "101")
        mi1 = _make_menu_item(headers_admin, h1, "A")
        mi2 = _make_menu_item(headers_admin, h2, "B")
        _make_order(headers_admin, h1, g1, rm1, [(mi1, 1)])
        _make_order(headers_admin, h2, g2, rm2, [(mi2, 1)])
        rec = _make_scoped_user(db_session, "rsi7_rec", "reception", h1)
        r = client.get(f"/api/room-service/orders?hotel_id={h2}", headers=_headers_for(rec))
        assert r.status_code == 200
        assert all(o["hotel_id"] == h1 for o in r.json())


# ===========================================================================
# 43-45. Computation
# ===========================================================================

class TestComputation:
    def test_total_amount_correct(self, headers_admin):
        h = _make_hotel(headers_admin, "RSC1", "Hotel C1")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi1 = _make_menu_item(headers_admin, h, "Burger", price=10.00)
        mi2 = _make_menu_item(headers_admin, h, "Fries", price=3.50)
        order = _make_order(headers_admin, h, g, rm, [(mi1, 2), (mi2, 1)])
        # 2*10 + 1*3.50 = 23.50
        assert Decimal(str(order["total_amount"])) == Decimal("23.50")

    def test_multiple_items_in_response(self, headers_admin):
        h = _make_hotel(headers_admin, "RSC2", "Hotel C2")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi1 = _make_menu_item(headers_admin, h, "Burger", price=10.00)
        mi2 = _make_menu_item(headers_admin, h, "Fries", price=3.50)
        order = _make_order(headers_admin, h, g, rm, [(mi1, 1), (mi2, 1)])
        assert len(order["items"]) == 2
        assert {it["menu_item_id"] for it in order["items"]} == {mi1, mi2}

    def test_unit_price_snapshot_preserved(self, headers_admin):
        h = _make_hotel(headers_admin, "RSC3", "Hotel C3")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger", price=10.00)
        order = _make_order(headers_admin, h, g, rm, [(mi, 2)])
        assert Decimal(str(order["items"][0]["unit_price"])) == Decimal("10.00")
        assert Decimal(str(order["total_amount"])) == Decimal("20.00")

        # Change menu price
        r = client.put(f"/api/restaurant/menu-items/{mi}", json={"price": 15.00}, headers=headers_admin)
        assert r.status_code == 200

        # Order snapshot unchanged
        fetched = client.get(f"/api/room-service/orders/{order['id']}", headers=headers_admin).json()
        assert Decimal(str(fetched["items"][0]["unit_price"])) == Decimal("10.00")
        assert Decimal(str(fetched["total_amount"])) == Decimal("20.00")


# ===========================================================================
# 46-47. Response safety
# ===========================================================================

class TestResponseSafety:
    def test_response_has_expected_fields(self, headers_admin):
        h = _make_hotel(headers_admin, "RSF1", "Hotel F1")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        for f in ("id", "hotel_id", "guest_id", "guest_full_name",
                  "room_id", "room_number", "status", "total_amount",
                  "currency", "notes", "items", "created_at", "updated_at"):
            assert f in order, f"missing: {f}"
        item = order["items"][0]
        for f in ("id", "menu_item_id", "menu_item_name", "quantity", "unit_price"):
            assert f in item, f"missing item field: {f}"

    def test_response_no_unexpected_fields(self, headers_admin):
        h = _make_hotel(headers_admin, "RSF2", "Hotel F2")
        g = _make_guest(headers_admin, h)
        rm = _make_room(headers_admin, h, "101")
        mi = _make_menu_item(headers_admin, h, "Burger")
        order = _make_order(headers_admin, h, g, rm, [(mi, 1)])
        for bad in ("password", "hashed_password", "token", "secret", "guest", "hotel", "room"):
            assert bad not in order


# ===========================================================================
# 48. Permission separation — reception's room_service access does NOT leak
#     into restaurant management
# ===========================================================================

class TestPermissionSeparation:
    def test_reception_room_service_perms_do_not_leak_to_restaurant(self):
        """Reception has room_service.create; must NOT have restaurant.create/update."""
        from backend.app.security.permissions import has_permission
        assert has_permission("reception", "room_service.create") is True
        assert has_permission("reception", "room_service.view") is True
        assert has_permission("reception", "room_service.update") is False
        assert has_permission("reception", "restaurant.create") is False
        assert has_permission("reception", "restaurant.update") is False
        assert has_permission("restaurant", "room_service.update") is True
        assert has_permission("restaurant", "room_service.create") is False