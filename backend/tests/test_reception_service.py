"""Phase 8.1 — Reception service tests."""
from datetime import date, datetime, timedelta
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
from backend.app.reception.exceptions import ReceptionError
from backend.app.reception.service import (
    get_dashboard,
    search_reservations,
    get_reservation_detail,
    list_available_rooms,
    check_in,
    check_out,
    assign_room,
    get_history,
)


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.query(HousekeepingTask).delete()  # Phase 8.2 cleanup
    db_session.query(Reservation).delete()
    db_session.query(Guest).delete()
    db_session.query(Room).delete()
    db_session.commit()


def _mk_hotel(db, name="H"):
    h = Hotel(name=name, code=f"C-{uuid4().hex[:8]}", is_active=True)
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


def _mk_guest(db, hid, first="Alice", last="Smith"):
    g = Guest(hotel_id=hid, first_name=first, last_name=last,
              email=f"{uuid4().hex[:8]}@g.test", is_active=True)
    db.add(g); db.commit(); db.refresh(g); return g


def _mk_reservation(db, hid, gid, rid, status="confirmed",
                    arrival=None, departure=None):
    if arrival is None:
        arrival = date.today()
    if departure is None:
        departure = arrival + timedelta(days=2)
    r = Reservation(hotel_id=hid, guest_id=gid, room_id=rid,
                    arrival_date=arrival, departure_date=departure,
                    total_price=200, currency="USD", status=status)
    db.add(r); db.commit(); db.refresh(r); return r


# ===========================================================================
# Dashboard
# ===========================================================================

class TestDashboard:
    def test_returns_all_expected_keys(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        d = get_dashboard(db_session, u)
        assert set(d.keys()) == {
            "arrivals_today", "departures_today", "currently_checked_in",
            "pending_checkin", "rooms_available", "rooms_occupied",
            "rooms_need_attention", "as_of",
        }
        assert all(isinstance(d[k], int) for k in d if k != "as_of")

    def test_global_user_rejected(self, db_session):
        u = _mk_user(db_session, None, role="admin")
        with pytest.raises(ReceptionError) as exc:
            get_dashboard(db_session, u)
        assert exc.value.code == "hotel_required"

    def test_counts_only_this_hotel(self, db_session):
        h1 = _mk_hotel(db_session, "H1"); h2 = _mk_hotel(db_session, "H2")
        u1 = _mk_user(db_session, h1.id)
        _mk_room(db_session, h1.id, "A-101", "available")
        _mk_room(db_session, h2.id, "B-999", "available")
        d = get_dashboard(db_session, u1)
        assert d["rooms_available"] == 1

    def test_pending_checkin_counts_confirmed_arrived(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed",
                        arrival=date.today() - timedelta(days=1))
        d = get_dashboard(db_session, u)
        assert d["pending_checkin"] == 1


# ===========================================================================
# Search + detail
# ===========================================================================

class TestSearch:
    def test_empty_results(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        assert search_reservations(db_session, u) == []

    def test_find_by_guest_name(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id, "Bob", "Jones")
        _mk_reservation(db_session, h.id, g.id, r.id)
        results = search_reservations(db_session, u, query="Bob")
        assert len(results) == 1
        assert results[0]["guest_first_name"] == "Bob"

    def test_find_by_room_number(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "777")
        g = _mk_guest(db_session, h.id)
        _mk_reservation(db_session, h.id, g.id, r.id)
        results = search_reservations(db_session, u, query="777")
        assert len(results) == 1
        assert results[0]["room_number"] == "777"

    def test_find_by_reservation_id(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id)
        results = search_reservations(db_session, u, reservation_id=res.id)
        assert len(results) == 1
        assert results[0]["id"] == res.id

    def test_cross_hotel_excluded(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        r2 = _mk_room(db_session, h2.id, "OUT")
        g2 = _mk_guest(db_session, h2.id)
        _mk_reservation(db_session, h2.id, g2.id, r2.id)
        assert search_reservations(db_session, u1) == []


class TestDetail:
    def test_detail_returns_full_row(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id)
        d = get_reservation_detail(db_session, u, res.id)
        assert d["id"] == res.id
        assert d["guest_first_name"] == g.first_name
        assert d["room_number"] == r.room_number
        assert d["nights"] == 2

    def test_detail_cross_hotel_not_found(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        r2 = _mk_room(db_session, h2.id)
        g2 = _mk_guest(db_session, h2.id)
        res2 = _mk_reservation(db_session, h2.id, g2.id, r2.id)
        with pytest.raises(ReceptionError) as exc:
            get_reservation_detail(db_session, u1, res2.id)
        assert exc.value.code == "not_found"


# ===========================================================================
# Available rooms
# ===========================================================================

class TestAvailableRooms:
    def test_only_available(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "A1", "available")
        _mk_room(db_session, h.id, "A2", "occupied")
        _mk_room(db_session, h.id, "A3", "maintenance")
        rooms = list_available_rooms(db_session, u)
        assert len(rooms) == 1
        assert rooms[0]["room_number"] == "A1"

    def test_cross_hotel_excluded(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        _mk_room(db_session, h2.id, "OTHER", "available")
        assert list_available_rooms(db_session, u1) == []


# ===========================================================================
# Check-in
# ===========================================================================

class TestCheckIn:
    def test_success(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "101", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed")
        out = check_in(db_session, u, res.id)
        assert out["status"] == "checked_in"
        assert out["room_number"] == "101"
        db_session.refresh(res); db_session.refresh(r)
        assert res.checked_in_at is not None
        assert res.checked_in_by_user_id == u.id
        assert r.status == "occupied"

    def test_invalid_status_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="pending")
        with pytest.raises(ReceptionError) as exc:
            check_in(db_session, u, res.id)
        assert exc.value.code == "invalid_status"

    def test_duplicate_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed")
        check_in(db_session, u, res.id)
        with pytest.raises(ReceptionError) as exc:
            check_in(db_session, u, res.id)
        assert exc.value.code == "already_checked_in"

    def test_cross_hotel_rejected(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        r2 = _mk_room(db_session, h2.id)
        g2 = _mk_guest(db_session, h2.id)
        res2 = _mk_reservation(db_session, h2.id, g2.id, r2.id, status="confirmed")
        with pytest.raises(ReceptionError) as exc:
            check_in(db_session, u1, res2.id)
        assert exc.value.code == "not_found"

    def test_room_already_occupied_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "101", "occupied")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed")
        with pytest.raises(ReceptionError) as exc:
            check_in(db_session, u, res.id)
        assert exc.value.code == "room_unavailable"

    def test_writes_audit(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed")
        check_in(db_session, u, res.id)
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "reception.checked_in" in events


# ===========================================================================
# Check-out
# ===========================================================================

class TestCheckOut:
    def _do_checkin(self, db):
        h = _mk_hotel(db); u = _mk_user(db, h.id)
        r = _mk_room(db, h.id, "101", "available")
        g = _mk_guest(db, h.id)
        res = _mk_reservation(db, h.id, g.id, r.id, status="confirmed")
        check_in(db, u, res.id)
        return h, u, r, g, res

    def test_success(self, db_session):
        h, u, r, g, res = self._do_checkin(db_session)
        out = check_out(db_session, u, res.id)
        assert out["status"] == "checked_out"
        db_session.refresh(res); db_session.refresh(r)
        assert res.checked_out_at is not None
        assert res.status == "completed"
        assert r.status == "available"

    def test_not_checked_in_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed")
        with pytest.raises(ReceptionError) as exc:
            check_out(db_session, u, res.id)
        assert exc.value.code == "not_checked_in"

    def test_duplicate_rejected(self, db_session):
        h, u, r, g, res = self._do_checkin(db_session)
        check_out(db_session, u, res.id)
        with pytest.raises(ReceptionError) as exc:
            check_out(db_session, u, res.id)
        assert exc.value.code == "already_checked_out"

    def test_writes_audit(self, db_session):
        h, u, r, g, res = self._do_checkin(db_session)
        check_out(db_session, u, res.id)
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "reception.checked_out" in events


# ===========================================================================
# Assign room
# ===========================================================================

class TestAssignRoom:
    def test_success(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "202", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r1.id, status="confirmed")
        out = assign_room(db_session, u, res.id, r2.id)
        assert out["room_number"] == "202"
        db_session.refresh(res)
        assert res.room_id == r2.id

    def test_occupied_target_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "202", "occupied")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r1.id, status="confirmed")
        with pytest.raises(ReceptionError) as exc:
            assign_room(db_session, u, res.id, r2.id)
        assert exc.value.code == "room_unavailable"

    def test_cross_hotel_room_rejected(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        r1 = _mk_room(db_session, h1.id, "101")
        r2 = _mk_room(db_session, h2.id, "202")
        g = _mk_guest(db_session, h1.id)
        res = _mk_reservation(db_session, h1.id, g.id, r1.id, status="confirmed")
        with pytest.raises(ReceptionError) as exc:
            assign_room(db_session, u1, res.id, r2.id)
        assert exc.value.code == "room_not_found"

    def test_conflicting_overlap_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101")
        r2 = _mk_room(db_session, h.id, "202")
        g1 = _mk_guest(db_session, h.id)
        g2 = _mk_guest(db_session, h.id)
        res1 = _mk_reservation(db_session, h.id, g1.id, r1.id, status="confirmed")
        _mk_reservation(db_session, h.id, g2.id, r2.id, status="confirmed")
        with pytest.raises(ReceptionError) as exc:
            assign_room(db_session, u, res1.id, r2.id)
        assert exc.value.code == "room_conflict"

    def test_after_checkin_rejected(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "202", "available")
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r1.id, status="confirmed")
        check_in(db_session, u, res.id)
        with pytest.raises(ReceptionError) as exc:
            assign_room(db_session, u, res.id, r2.id)
        assert exc.value.code == "already_checked_in"


# ===========================================================================
# History
# ===========================================================================

class TestHistory:
    def test_empty(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        out = get_history(db_session, u)
        assert out["items"] == []
        assert out["count"] == 0

    def test_returns_reception_events_only(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id)
        g = _mk_guest(db_session, h.id)
        res = _mk_reservation(db_session, h.id, g.id, r.id, status="confirmed")
        check_in(db_session, u, res.id)
        # Add a non-reception event that should be filtered out
        from backend.app.audit.service import record_event
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u, hotel_id=h.id)
        db_session.commit()
        out = get_history(db_session, u)
        assert out["count"] == 1
        assert out["items"][0]["event_type"] == "reception.checked_in"

    def test_cross_hotel_excluded(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id); u2 = _mk_user(db_session, h2.id)
        r2 = _mk_room(db_session, h2.id)
        g2 = _mk_guest(db_session, h2.id)
        res2 = _mk_reservation(db_session, h2.id, g2.id, r2.id, status="confirmed")
        check_in(db_session, u2, res2.id)
        out = get_history(db_session, u1)
        assert out["count"] == 0
