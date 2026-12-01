"""Phase 8.2 — Reception integration with housekeeping tests."""
from datetime import date, timedelta
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.guest import Guest
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.reception.exceptions import ReceptionError
from backend.app.reception.service import check_in, check_out, list_available_rooms


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.query(HousekeepingTask).delete()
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


class TestCheckoutCreatesTask:
    def test_checkout_creates_pending_task(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        check_in(db_session, u, res.id)
        assert db_session.query(HousekeepingTask).count() == 0
        check_out(db_session, u, res.id)
        tasks = db_session.query(HousekeepingTask).all()
        assert len(tasks) == 1
        assert tasks[0].room_id == room.id
        assert tasks[0].status == "pending"
        assert tasks[0].priority == "normal"

    def test_checkout_emits_housekeeping_event(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        check_in(db_session, u, res.id)
        check_out(db_session, u, res.id)
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "housekeeping.task_created" in events


class TestAvailableRoomsExcludesTasks:
    def test_pending_task_excludes_room(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "202", "available")
        db_session.add(HousekeepingTask(hotel_id=h.id, room_id=r2.id,
                                         status="pending", priority="normal"))
        db_session.commit()
        rooms = list_available_rooms(db_session, u)
        assert len(rooms) == 1
        assert rooms[0]["room_number"] == "101"

    def test_in_progress_task_excludes_room(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "101", "available")
        db_session.add(HousekeepingTask(hotel_id=h.id, room_id=r.id,
                                         status="in_progress", priority="normal"))
        db_session.commit()
        assert list_available_rooms(db_session, u) == []

    def test_completed_task_still_available(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "101", "available")
        db_session.add(HousekeepingTask(hotel_id=h.id, room_id=r.id,
                                         status="completed", priority="normal"))
        db_session.commit()
        assert len(list_available_rooms(db_session, u)) == 1


class TestCheckinGuard:
    def test_checkin_blocked_by_pending_task(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        db_session.add(HousekeepingTask(hotel_id=h.id, room_id=room.id,
                                         status="pending", priority="normal"))
        db_session.commit()
        with pytest.raises(ReceptionError) as exc:
            check_in(db_session, u, res.id)
        assert exc.value.code == "room_needs_cleaning"

    def test_checkin_ok_after_completed_task(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, room.id, status="confirmed")
        db_session.add(HousekeepingTask(hotel_id=h.id, room_id=room.id,
                                         status="completed", priority="normal"))
        db_session.commit()
        out = check_in(db_session, u, res.id)
        assert out["status"] == "checked_in"
