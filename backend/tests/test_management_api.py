"""Phase 9.1 — Management Dashboard tests."""
from datetime import date, timedelta
from uuid import uuid4
import pytest
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.guest import Guest
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    def _do():
        from backend.app.database.models.housekeeping_task import HousekeepingTask
        from backend.app.database.models.maintenance_task import MaintenanceTask
        from backend.app.database.models.restaurant import Order, OrderItem
        try:
            db_session.query(HousekeepingTask).delete()
            db_session.query(MaintenanceTask).delete()
            db_session.query(OrderItem).delete()
            db_session.query(Order).delete()
            db_session.query(Reservation).delete()
            db_session.query(Guest).delete()
            db_session.query(Room).delete()
            db_session.commit()
        except Exception:
            db_session.rollback()
    _do()
    yield
    _do()


def _mk_hotel(db):
    h = Hotel(name=f"H-{uuid4().hex[:6]}", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _mk_user(db, hid, role="manager"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


def _mk_room(db, hid, status="available", number=None):
    # Auto-generate unique room number if not provided
    rn = number if number is not None else f"R-{uuid4().hex[:6]}"
    r = Room(hotel_id=hid, room_number=rn, room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status=status, is_active=True)
    db.add(r); db.commit(); db.refresh(r); return r


def _mk_guest(db, hid):
    g = Guest(hotel_id=hid, first_name="A", last_name="B",
              email=f"{uuid4().hex[:8]}@g.test", is_active=True)
    db.add(g); db.commit(); db.refresh(g); return g


def _mk_res(db, hid, gid, rid, arr, dep, status="confirmed"):
    r = Reservation(hotel_id=hid, guest_id=gid, room_id=rid,
                    arrival_date=arr, departure_date=dep,
                    total_price=200, currency="USD", status=status)
    db.add(r); db.commit(); db.refresh(r); return r


def _headers(u):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(u.id)})}"}


class TestManagementDashboard:
    def test_occupancy_calculation(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "available")   # auto room number
        _mk_room(db_session, h.id, "occupied")    # auto room number
        r = client.get("/api/management/dashboard", headers=_headers(u))
        assert r.status_code == 200
        data = r.json()
        assert data["available_rooms"] == 1
        assert data["occupied_rooms"] == 1
        assert data["occupancy_rate"] == 50.0

    def test_maintenance_room_excluded_from_available(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "available")
        _mk_room(db_session, h.id, "maintenance")
        r = client.get("/api/management/dashboard", headers=_headers(u))
        data = r.json()
        assert data["available_rooms"] == 1
        assert data["maintenance_rooms"] == 1

    def test_upcoming_arrivals(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room1 = _mk_room(db_session, h.id)
        room2 = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        today = date.today()
        # Arrival today (counts in todays_arrivals)
        _mk_res(db_session, h.id, g.id, room1.id, today, today + timedelta(days=2))
        # Arrival 3 days from now (counts in upcoming_arrivals_7_days)
        _mk_res(db_session, h.id, g.id, room2.id, today + timedelta(days=3), today + timedelta(days=5))
        r = client.get("/api/management/dashboard", headers=_headers(u))
        data = r.json()
        assert data["todays_arrivals"] == 1
        assert data["upcoming_arrivals_7_days"] == 1

    def test_reservation_distribution(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room1 = _mk_room(db_session, h.id)
        room2 = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        today = date.today()
        _mk_res(db_session, h.id, g.id, room1.id, today, today + timedelta(days=1), status="confirmed")
        _mk_res(db_session, h.id, g.id, room2.id, today, today + timedelta(days=1), status="cancelled")
        r = client.get("/api/management/dashboard", headers=_headers(u))
        dist = r.json()["reservation_status_distribution"]
        assert dist.get("confirmed") == 1
        assert dist.get("cancelled") == 1

    def test_unauthorized_access(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id, role="guest")
        r = client.get("/api/management/dashboard", headers=_headers(u))
        assert r.status_code == 403
