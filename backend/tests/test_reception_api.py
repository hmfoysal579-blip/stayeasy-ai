"""Phase 8.1 — Reception API endpoint tests."""
from datetime import date, timedelta
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.guest import Guest
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from backend.app.reception.service import check_in
from .conftest import client


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.query(HousekeepingTask).delete()  # Phase 8.2 cleanup
    db_session.query(Reservation).delete()
    db_session.query(Guest).delete()
    db_session.query(Room).delete()
    db_session.commit()


def _mk_hotel(db):
    h = Hotel(name="H", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _mk_user(db, hid, role="admin"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


def _mk_room(db, hid, num="101", status="available"):
    r = Room(hotel_id=hid, room_number=num, room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status=status, is_active=True)
    db.add(r); db.commit(); db.refresh(r); return r


def _mk_guest(db, hid):
    g = Guest(hotel_id=hid, first_name="Alice", last_name="Smith",
              email=f"{uuid4().hex[:8]}@g.test", is_active=True)
    db.add(g); db.commit(); db.refresh(g); return g


def _mk_reservation(db, hid, gid, rid, status="confirmed"):
    r = Reservation(hotel_id=hid, guest_id=gid, room_id=rid,
                    arrival_date=date.today(),
                    departure_date=date.today() + timedelta(days=2),
                    total_price=200, currency="USD", status=status)
    db.add(r); db.commit(); db.refresh(r); return r


def _headers(u):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(u.id)})}"}


# ===========================================================================
# Auth
# ===========================================================================

class TestAuth:
    def test_all_endpoints_require_auth(self):
        for path in ["/api/reception/dashboard",
                     "/api/reception/rooms/available",
                     "/api/reception/reservations",
                     "/api/reception/history"]:
            r = client.get(path)
            assert r.status_code in (401, 403), f"{path} not protected"

    def test_guest_role_denied_on_dashboard(self, db_session):
        h = _mk_hotel(db_session)
        g = _mk_user(db_session, h.id, role="guest")
        r = client.get("/api/reception/dashboard", headers=_headers(g))
        assert r.status_code == 403

    def test_global_user_denied(self, db_session):
        u = _mk_user(db_session, None, role="admin")
        r = client.get("/api/reception/dashboard", headers=_headers(u))
        assert r.status_code == 403


# ===========================================================================
# Dashboard
# ===========================================================================

class TestDashboardEndpoint:
    def test_returns_expected_shape(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = client.get("/api/reception/dashboard", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        for k in ["arrivals_today", "departures_today", "currently_checked_in",
                  "pending_checkin", "rooms_available", "rooms_occupied",
                  "rooms_need_attention", "as_of"]:
            assert k in body

    def test_scoped_to_hotel(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        _mk_room(db_session, h1.id, "A1", "available")
        _mk_room(db_session, h2.id, "B1", "available")
        r = client.get("/api/reception/dashboard", headers=_headers(u1))
        assert r.json()["rooms_available"] == 1


# ===========================================================================
# Search
# ===========================================================================

class TestSearchEndpoint:
    def test_empty(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = client.get("/api/reception/reservations", headers=_headers(u))
        assert r.status_code == 200
        assert r.json() == []

    def test_finds_matching_reservation(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "555")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id)
        r = client.get("/api/reception/reservations?q=555", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        assert len(body) == 1
        assert body[0]["id"] == res.id
        assert body[0]["room_number"] == "555"

    def test_cross_hotel_excluded(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        room2 = _mk_room(db_session, h2.id, "OTHER")
        g2 = _mk_guest(db_session, h2.id)
        _mk_reservation(db_session, h2.id, g2.id, room2.id)
        r = client.get("/api/reception/reservations", headers=_headers(u1))
        assert r.json() == []


# ===========================================================================
# Detail
# ===========================================================================

class TestDetailEndpoint:
    def test_get_own(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id)
        r = client.get(f"/api/reception/reservations/{res.id}", headers=_headers(u))
        assert r.status_code == 200
        assert r.json()["id"] == res.id

    def test_cross_hotel_404(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        room2 = _mk_room(db_session, h2.id)
        g2 = _mk_guest(db_session, h2.id)
        res2 = _mk_reservation(db_session, h2.id, g2.id, room2.id)
        r = client.get(f"/api/reception/reservations/{res2.id}", headers=_headers(u1))
        assert r.status_code == 404


# ===========================================================================
# Available rooms
# ===========================================================================

class TestAvailableRoomsEndpoint:
    def test_returns_list(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "A1", "available")
        _mk_room(db_session, h.id, "A2", "occupied")
        r = client.get("/api/reception/rooms/available", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        assert body["count"] == 1
        assert body["items"][0]["room_number"] == "A1"


# ===========================================================================
# Check-in / check-out
# ===========================================================================

class TestCheckinEndpoint:
    def test_success(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        r = client.post("/api/reception/check-in", headers=_headers(u),
                        json={"reservation_id": res.id})
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "checked_in"
        assert body["room_number"] == "101"

    def test_duplicate_409(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        # First via service
        check_in(db_session, u, res.id)
        # Second via API
        r = client.post("/api/reception/check-in", headers=_headers(u),
                        json={"reservation_id": res.id})
        assert r.status_code == 409

    def test_invalid_status_409(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="pending")
        r = client.post("/api/reception/check-in", headers=_headers(u),
                        json={"reservation_id": res.id})
        assert r.status_code == 409

    def test_cross_hotel_404(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        room2 = _mk_room(db_session, h2.id)
        g2 = _mk_guest(db_session, h2.id)
        res2 = _mk_reservation(db_session, h2.id, g2.id, room2.id, status="confirmed")
        r = client.post("/api/reception/check-in", headers=_headers(u1),
                        json={"reservation_id": res2.id})
        assert r.status_code == 404


class TestCheckoutEndpoint:
    def test_success(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        check_in(db_session, u, res.id)
        r = client.post("/api/reception/check-out", headers=_headers(u),
                        json={"reservation_id": res.id})
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "checked_out"
        assert body["room_number"] == "101"

    def test_not_checked_in_409(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        r = client.post("/api/reception/check-out", headers=_headers(u),
                        json={"reservation_id": res.id})
        assert r.status_code == 409


# ===========================================================================
# Assign room
# ===========================================================================

class TestAssignRoomEndpoint:
    def test_success(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "202", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r1.id, status="confirmed")
        r = client.post("/api/reception/assign-room", headers=_headers(u),
                        json={"reservation_id": res.id, "room_id": r2.id})
        assert r.status_code == 200
        assert r.json()["room_number"] == "202"

    def test_occupied_target_409(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "202", "occupied")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r1.id, status="confirmed")
        r = client.post("/api/reception/assign-room", headers=_headers(u),
                        json={"reservation_id": res.id, "room_id": r2.id})
        assert r.status_code == 409


# ===========================================================================
# History
# ===========================================================================

class TestHistoryEndpoint:
    def test_empty(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = client.get("/api/reception/history", headers=_headers(u))
        assert r.status_code == 200
        assert r.json()["count"] == 0

    def test_records_checkin(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        client.post("/api/reception/check-in", headers=_headers(u),
                    json={"reservation_id": res.id})
        r = client.get("/api/reception/history", headers=_headers(u))
        body = r.json()
        assert body["count"] >= 1
        event_types = [i["event_type"] for i in body["items"]]
        assert "reception.checked_in" in event_types
