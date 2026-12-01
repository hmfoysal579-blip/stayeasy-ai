"""Step 3.4 Reservation API tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from datetime import date, timedelta
from decimal import Decimal
import pytest
from fastapi import status

from backend.app.database.models.user import User
from backend.app.database.models.reservation import Reservation
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

D0 = date(2027, 1, 1)
D1 = date(2027, 1, 3)    # 2 nights
D2 = date(2027, 1, 5)
D3 = date(2027, 1, 8)
D4 = date(2027, 1, 10)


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


def _make_reservation(
    headers, hotel_id, guest_id, room_id,
    arrival=D0, departure=D1, total_price=200.00,
):
    r = client.post(
        "/api/reservations",
        json={
            "hotel_id": hotel_id,
            "guest_id": guest_id,
            "room_id": room_id,
            "arrival_date": arrival.isoformat(),
            "departure_date": departure.isoformat(),
            "total_price": total_price,
        },
        headers=headers,
    )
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
        username="res_maint", email="res_maint@test.com",
        hashed_password=hash_password("password123"),
        full_name="Res Maint", role="maintenance", is_active=True,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


@pytest.fixture
def restaurant_user(db_session):
    u = User(
        username="res_rest", email="res_rest@test.com",
        hashed_password=hash_password("password123"),
        full_name="Res Rest", role="restaurant", is_active=True,
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


@pytest.fixture
def headers_maintenance(maintenance_user):
    return _headers_for(maintenance_user)


@pytest.fixture
def headers_restaurant(restaurant_user):
    return _headers_for(restaurant_user)


# ===========================================================================
# 1-5. Authentication
# ===========================================================================

class TestAuthentication:
    def test_create_unauthenticated_401(self):
        r = client.post("/api/reservations", json={})
        assert r.status_code == 401

    def test_list_unauthenticated_401(self):
        r = client.get("/api/reservations")
        assert r.status_code == 401

    def test_get_unauthenticated_401(self):
        r = client.get("/api/reservations/1")
        assert r.status_code == 401

    def test_update_unauthenticated_401(self):
        r = client.put("/api/reservations/1", json={"total_price": 100})
        assert r.status_code == 401

    def test_delete_unauthenticated_401(self):
        r = client.delete("/api/reservations/1")
        assert r.status_code == 401


# ===========================================================================
# 6-10. Create permission denials
# ===========================================================================

class TestCreateDenied:
    def _payload(self, headers_admin):
        hid = _make_hotel(headers_admin, "P_DENY_H", "Hotel P")
        gid = _make_guest(headers_admin, hid)
        rid = _make_room(headers_admin, hid, "P_DENY_R")
        return {
            "hotel_id": hid, "guest_id": gid, "room_id": rid,
            "arrival_date": D0.isoformat(),
            "departure_date": D1.isoformat(),
            "total_price": 100.0,
        }

    def test_housekeeping_cannot_create_403(self, headers_admin, headers_housekeeping):
        r = client.post("/api/reservations", json=self._payload(headers_admin), headers=headers_housekeeping)
        assert r.status_code == 403

    def test_maintenance_cannot_create_403(self, headers_admin, headers_maintenance):
        r = client.post("/api/reservations", json=self._payload(headers_admin), headers=headers_maintenance)
        assert r.status_code == 403

    def test_restaurant_cannot_create_403(self, headers_admin, headers_restaurant):
        r = client.post("/api/reservations", json=self._payload(headers_admin), headers=headers_restaurant)
        assert r.status_code == 403

    def test_guest_role_cannot_create_403(self, headers_admin, headers_guest):
        r = client.post("/api/reservations", json=self._payload(headers_admin), headers=headers_guest)
        assert r.status_code == 403

    def test_housekeeping_cannot_list_403(self, headers_housekeeping):
        r = client.get("/api/reservations", headers=headers_housekeeping)
        assert r.status_code == 403


# ===========================================================================
# 11-12. Create success
# ===========================================================================

class TestCreateSuccess:
    def test_admin_can_create_201(self, headers_admin):
        hid = _make_hotel(headers_admin, "ADM_H", "Hotel Adm")
        gid = _make_guest(headers_admin, hid)
        rid = _make_room(headers_admin, hid, "A1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 200.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 201
        body = r.json()
        assert body["status"] == "pending"
        assert body["nights"] == 2

    def test_reception_can_create_201(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "REC_H", "Hotel Rec")
        gid = _make_guest(headers_admin, hid)
        rid = _make_room(headers_admin, hid, "R1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 200.0,
            },
            headers=headers_reception,
        )
        assert r.status_code == 201


# ===========================================================================
# 13-20. Create validation
# ===========================================================================

class TestCreateValidation:
    def test_nonexistent_hotel_404(self, headers_admin):
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": 999999, "guest_id": 1, "room_id": 1,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_guest_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "NV_G", "Hotel NV")
        rid = _make_room(headers_admin, hid, "NV1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": 999999, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_nonexistent_room_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "NV_R", "Hotel NVR")
        gid = _make_guest(headers_admin, hid)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": 999999,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_guest_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "XH_H1", "Hotel X1")
        h2 = _make_hotel(headers_admin, "XH_H2", "Hotel X2")
        gid = _make_guest(headers_admin, h2)
        rid = _make_room(headers_admin, h1, "XH1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": h1, "guest_id": gid, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_room_from_other_hotel_404(self, headers_admin):
        h1 = _make_hotel(headers_admin, "XR_H1", "Hotel Y1")
        h2 = _make_hotel(headers_admin, "XR_H2", "Hotel Y2")
        gid = _make_guest(headers_admin, h1)
        rid = _make_room(headers_admin, h2, "XR1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": h1, "guest_id": gid, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 404

    def test_invalid_date_range_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "IR_H", "Hotel IR")
        gid = _make_guest(headers_admin, hid)
        rid = _make_room(headers_admin, hid, "IR1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D1.isoformat(),
                "departure_date": D0.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_negative_price_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "NP_H", "Hotel NP")
        gid = _make_guest(headers_admin, hid)
        rid = _make_room(headers_admin, hid, "NP1")
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": -1,
            },
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_scoped_user_cross_hotel_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "SH_H1", "Hotel S1")
        h2 = _make_hotel(headers_admin, "SH_H2", "Hotel S2")
        gid = _make_guest(headers_admin, h2)
        rid = _make_room(headers_admin, h2, "SH1")
        rec = _make_scoped_user(db_session, "res_sh_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": h2, "guest_id": gid, "room_id": rid,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=hh,
        )
        assert r.status_code == 404


# ===========================================================================
# 21-25. Read
# ===========================================================================

class TestRead:
    def test_admin_lists_all(self, headers_admin):
        h1 = _make_hotel(headers_admin, "RL_H1", "Hotel R1")
        h2 = _make_hotel(headers_admin, "RL_H2", "Hotel R2")
        g1 = _make_guest(headers_admin, h1); r1 = _make_room(headers_admin, h1, "RL1")
        g2 = _make_guest(headers_admin, h2); r2 = _make_room(headers_admin, h2, "RL2")
        _make_reservation(headers_admin, h1, g1, r1, arrival=D0, departure=D1)
        _make_reservation(headers_admin, h2, g2, r2, arrival=D0, departure=D1)
        r = client.get("/api/reservations", headers=headers_admin)
        assert r.status_code == 200
        hotel_ids = {x["hotel_id"] for x in r.json()}
        assert h1 in hotel_ids and h2 in hotel_ids

    def test_scoped_user_lists_own_hotel(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "RS_H1", "Hotel RS1")
        h2 = _make_hotel(headers_admin, "RS_H2", "Hotel RS2")
        g1 = _make_guest(headers_admin, h1); r1 = _make_room(headers_admin, h1, "RS1")
        g2 = _make_guest(headers_admin, h2); r2 = _make_room(headers_admin, h2, "RS2")
        _make_reservation(headers_admin, h1, g1, r1, arrival=D0, departure=D1)
        _make_reservation(headers_admin, h2, g2, r2, arrival=D0, departure=D1)
        rec = _make_scoped_user(db_session, "res_rs_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.get("/api/reservations", headers=hh)
        assert r.status_code == 200
        assert all(x["hotel_id"] == h1 for x in r.json())

    def test_get_by_id_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "RG_H", "Hotel RG")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "RG1")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.get(f"/api/reservations/{res['id']}", headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["id"] == res["id"]

    def test_get_missing_404(self, headers_admin):
        r = client.get("/api/reservations/999999", headers=headers_admin)
        assert r.status_code == 404

    def test_filter_by_guest_id(self, headers_admin):
        hid = _make_hotel(headers_admin, "RF_H", "Hotel RF")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "RF1")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.get(f"/api/reservations?guest_id={gid}", headers=headers_admin)
        assert r.status_code == 200
        rows = r.json()
        assert len(rows) == 1 and rows[0]["id"] == res["id"]


# ===========================================================================
# 26-31. Update
# ===========================================================================

class TestUpdate:
    def test_admin_updates_price_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "UP_H1", "Hotel U1")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "U1")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(f"/api/reservations/{res['id']}", json={"total_price": 500.00}, headers=headers_admin)
        assert r.status_code == 200
        assert Decimal(str(r.json()["total_price"])) == Decimal("500.00")

    def test_admin_updates_dates_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "UP_H2", "Hotel U2")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "U2")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(
            f"/api/reservations/{res['id']}",
            json={"arrival_date": D2.isoformat(), "departure_date": D3.isoformat()},
            headers=headers_admin,
        )
        assert r.status_code == 200
        assert r.json()["nights"] == 3

    def test_reception_updates_200(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "UP_H3", "Hotel U3")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "U3")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(f"/api/reservations/{res['id']}", json={"total_price": 300.00}, headers=headers_reception)
        assert r.status_code == 200

    def test_invalid_date_range_422(self, headers_admin):
        hid = _make_hotel(headers_admin, "UP_H4", "Hotel U4")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "U4")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(
            f"/api/reservations/{res['id']}",
            json={"departure_date": D0.isoformat()},  # earlier than arrival
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_hotel_id_not_changeable(self, headers_admin):
        h1 = _make_hotel(headers_admin, "UP_H5", "Hotel U5")
        h2 = _make_hotel(headers_admin, "UP_H6", "Hotel U6")
        gid = _make_guest(headers_admin, h1); rid = _make_room(headers_admin, h1, "U5")
        res = _make_reservation(headers_admin, h1, gid, rid)
        r = client.put(
            f"/api/reservations/{res['id']}",
            json={"hotel_id": h2},
            headers=headers_admin,
        )
        # hotel_id is not in the schema; extra field ignored, or 422 if strict.
        assert r.status_code in (200, 422)
        check = client.get(f"/api/reservations/{res['id']}", headers=headers_admin).json()
        assert check["hotel_id"] == h1

    def test_update_housekeeping_403(self, headers_admin, headers_housekeeping):
        hid = _make_hotel(headers_admin, "UP_H7", "Hotel U7")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "U7")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(f"/api/reservations/{res['id']}", json={"total_price": 900}, headers=headers_housekeeping)
        assert r.status_code == 403


# ===========================================================================
# 32-35. Cancel
# ===========================================================================

class TestCancel:
    def test_admin_cancels_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "CN_H1", "Hotel C1")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "C1")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.delete(f"/api/reservations/{res['id']}", headers=headers_admin)
        assert r.status_code == 200
        check = client.get(f"/api/reservations/{res['id']}", headers=headers_admin).json()
        assert check["status"] == "cancelled"

    def test_manager_cancels_200(self, headers_admin, headers_manager):
        hid = _make_hotel(headers_admin, "CN_H2", "Hotel C2")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "C2")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.delete(f"/api/reservations/{res['id']}", headers=headers_manager)
        assert r.status_code == 200

    def test_reception_cancels_200(self, headers_admin, headers_reception):
        hid = _make_hotel(headers_admin, "CN_H3", "Hotel C3")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "C3")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.delete(f"/api/reservations/{res['id']}", headers=headers_reception)
        assert r.status_code == 200

    def test_already_cancelled_404(self, headers_admin):
        hid = _make_hotel(headers_admin, "CN_H4", "Hotel C4")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "C4")
        res = _make_reservation(headers_admin, hid, gid, rid)
        client.delete(f"/api/reservations/{res['id']}", headers=headers_admin)
        r = client.delete(f"/api/reservations/{res['id']}", headers=headers_admin)
        assert r.status_code == 404


# ===========================================================================
# 36-39. Overlap
# ===========================================================================

class TestOverlap:
    def test_overlapping_same_room_409(self, headers_admin):
        hid = _make_hotel(headers_admin, "OV_H1", "Hotel O1")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "O1")
        _make_reservation(headers_admin, hid, gid, rid, arrival=D0, departure=D3)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D1.isoformat(),  # overlaps
                "departure_date": D2.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 409

    def test_adjacent_dates_ok(self, headers_admin):
        hid = _make_hotel(headers_admin, "OV_H2", "Hotel O2")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "O2")
        _make_reservation(headers_admin, hid, gid, rid, arrival=D0, departure=D1)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D1.isoformat(),   # same day as checkout
                "departure_date": D2.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 201

    def test_different_room_ok(self, headers_admin):
        hid = _make_hotel(headers_admin, "OV_H3", "Hotel O3")
        gid = _make_guest(headers_admin, hid)
        r1 = _make_room(headers_admin, hid, "O3A")
        r2 = _make_room(headers_admin, hid, "O3B")
        _make_reservation(headers_admin, hid, gid, r1, arrival=D0, departure=D3)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": r2,
                "arrival_date": D0.isoformat(),
                "departure_date": D3.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 201

    def test_cancelled_does_not_block(self, headers_admin):
        hid = _make_hotel(headers_admin, "OV_H4", "Hotel O4")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "O4")
        res = _make_reservation(headers_admin, hid, gid, rid, arrival=D0, departure=D3)
        client.delete(f"/api/reservations/{res['id']}", headers=headers_admin)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": hid, "guest_id": gid, "room_id": rid,
                "arrival_date": D1.isoformat(),
                "departure_date": D2.isoformat(),
                "total_price": 100.0,
            },
            headers=headers_admin,
        )
        assert r.status_code == 201


# ===========================================================================
# 40-43. Status transitions
# ===========================================================================

class TestStatusTransitions:
    def test_pending_to_confirmed_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "ST_H1", "Hotel T1")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "T1")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(f"/api/reservations/{res['id']}", json={"status": "confirmed"}, headers=headers_admin)
        assert r.status_code == 200
        assert r.json()["status"] == "confirmed"

    def test_pending_to_completed_400(self, headers_admin):
        hid = _make_hotel(headers_admin, "ST_H2", "Hotel T2")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "T2")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(f"/api/reservations/{res['id']}", json={"status": "completed"}, headers=headers_admin)
        assert r.status_code == 400

    def test_confirmed_to_completed_200(self, headers_admin):
        hid = _make_hotel(headers_admin, "ST_H3", "Hotel T3")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "T3")
        res = _make_reservation(headers_admin, hid, gid, rid)
        client.put(f"/api/reservations/{res['id']}", json={"status": "confirmed"}, headers=headers_admin)
        r = client.put(f"/api/reservations/{res['id']}", json={"status": "completed"}, headers=headers_admin)
        assert r.status_code == 200

    def test_put_to_cancelled_400(self, headers_admin):
        hid = _make_hotel(headers_admin, "ST_H4", "Hotel T4")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "T4")
        res = _make_reservation(headers_admin, hid, gid, rid)
        r = client.put(f"/api/reservations/{res['id']}", json={"status": "cancelled"}, headers=headers_admin)
        assert r.status_code == 400


# ===========================================================================
# 44-47. Hotel isolation
# ===========================================================================

class TestHotelIsolation:
    def test_scoped_get_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "IS_H1", "Hotel I1")
        h2 = _make_hotel(headers_admin, "IS_H2", "Hotel I2")
        gid = _make_guest(headers_admin, h2); rid = _make_room(headers_admin, h2, "IS1")
        foreign = _make_reservation(headers_admin, h2, gid, rid)
        rec = _make_scoped_user(db_session, "res_is_rec", "reception", h1)
        hh = _headers_for(rec)
        r = client.get(f"/api/reservations/{foreign['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_update_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "IS_H3", "Hotel I3")
        h2 = _make_hotel(headers_admin, "IS_H4", "Hotel I4")
        gid = _make_guest(headers_admin, h2); rid = _make_room(headers_admin, h2, "IS2")
        foreign = _make_reservation(headers_admin, h2, gid, rid)
        rec = _make_scoped_user(db_session, "res_is_rec2", "reception", h1)
        hh = _headers_for(rec)
        r = client.put(f"/api/reservations/{foreign['id']}", json={"total_price": 100}, headers=hh)
        assert r.status_code == 404

    def test_scoped_delete_foreign_404(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "IS_H5", "Hotel I5")
        h2 = _make_hotel(headers_admin, "IS_H6", "Hotel I6")
        gid = _make_guest(headers_admin, h2); rid = _make_room(headers_admin, h2, "IS3")
        foreign = _make_reservation(headers_admin, h2, gid, rid)
        adm = _make_scoped_user(db_session, "res_is_adm", "admin", h1)
        hh = _headers_for(adm)
        r = client.delete(f"/api/reservations/{foreign['id']}", headers=hh)
        assert r.status_code == 404

    def test_scoped_cannot_reference_foreign_room(self, db_session, headers_admin):
        h1 = _make_hotel(headers_admin, "IS_H7", "Hotel I7")
        h2 = _make_hotel(headers_admin, "IS_H8", "Hotel I8")
        g2 = _make_guest(headers_admin, h2); r2 = _make_room(headers_admin, h2, "IS4")
        rec = _make_scoped_user(db_session, "res_is_rec3", "reception", h1)
        hh = _headers_for(rec)
        r = client.post(
            "/api/reservations",
            json={
                "hotel_id": h2, "guest_id": g2, "room_id": r2,
                "arrival_date": D0.isoformat(),
                "departure_date": D1.isoformat(),
                "total_price": 100.0,
            },
            headers=hh,
        )
        assert r.status_code == 404


# ===========================================================================
# 48-49. Response safety
# ===========================================================================

class TestResponseSafety:
    def test_response_fields_present(self, headers_admin):
        hid = _make_hotel(headers_admin, "SA_H1", "Hotel S1")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "SA1")
        res = _make_reservation(headers_admin, hid, gid, rid)
        for f in (
            "id", "hotel_id", "guest_id", "room_id",
            "arrival_date", "departure_date", "nights",
            "total_price", "currency", "status",
            "created_at", "updated_at",
        ):
            assert f in res, f"missing field: {f}"
        assert res["nights"] == 2

    def test_response_no_unexpected_fields(self, headers_admin):
        hid = _make_hotel(headers_admin, "SA_H2", "Hotel S2")
        gid = _make_guest(headers_admin, hid); rid = _make_room(headers_admin, hid, "SA2")
        res = _make_reservation(headers_admin, hid, gid, rid)
        for bad in (
            "password", "hashed_password", "token", "secret",
            "guest", "room", "hotel",  # no nested objects
        ):
            assert bad not in res, f"unexpected field: {bad}"