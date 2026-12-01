"""Phase 8.2 — Housekeeping service tests."""
from datetime import datetime, timedelta
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.housekeeping.exceptions import HousekeepingError
from backend.app.housekeeping.service import get_dashboard, get_history


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.query(HousekeepingTask).delete()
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


def _mk_task(db, hid, rid, status="pending", priority="normal"):
    t = HousekeepingTask(hotel_id=hid, room_id=rid,
                          status=status, priority=priority)
    db.add(t); db.commit(); db.refresh(t); return t


# ===========================================================================
# Dashboard
# ===========================================================================

class TestDashboard:
    def test_returns_all_expected_keys(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        d = get_dashboard(db_session, u)
        assert set(d.keys()) == {
            "total_rooms", "rooms_requiring_cleaning", "rooms_being_cleaned",
            "rooms_clean_ready", "rooms_out_of_service", "pending_tasks",
            "in_progress_tasks", "completed_tasks_today", "overdue_tasks", "as_of",
        }
        assert all(isinstance(d[k], int) for k in d if k != "as_of")

    def test_global_user_rejected(self, db_session):
        u = _mk_user(db_session, None, role="admin")
        with pytest.raises(HousekeepingError) as exc:
            get_dashboard(db_session, u)
        assert exc.value.code == "hotel_required"

    def test_empty_hotel(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        d = get_dashboard(db_session, u)
        assert d["total_rooms"] == 0
        assert d["rooms_requiring_cleaning"] == 0
        assert d["pending_tasks"] == 0

    def test_rooms_requiring_cleaning_counts_distinct(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101")
        r2 = _mk_room(db_session, h.id, "102")
        _mk_task(db_session, h.id, r1.id, "pending")
        _mk_task(db_session, h.id, r1.id, "pending")  # duplicate for same room
        _mk_task(db_session, h.id, r2.id, "pending")
        d = get_dashboard(db_session, u)
        assert d["rooms_requiring_cleaning"] == 2  # distinct rooms

    def test_rooms_being_cleaned(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101")
        _mk_task(db_session, h.id, r1.id, "in_progress")
        d = get_dashboard(db_session, u)
        assert d["rooms_being_cleaned"] == 1

    def test_clean_ready_excludes_active_task_rooms(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r1 = _mk_room(db_session, h.id, "101", "available")
        r2 = _mk_room(db_session, h.id, "102", "available")
        _mk_task(db_session, h.id, r1.id, "pending")
        d = get_dashboard(db_session, u)
        assert d["rooms_clean_ready"] == 1  # only r2

    def test_out_of_service_counted(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "101", "out_of_service")
        d = get_dashboard(db_session, u)
        assert d["rooms_out_of_service"] == 1

    def test_task_counts(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "101")
        _mk_task(db_session, h.id, r.id, "pending")
        _mk_task(db_session, h.id, r.id, "in_progress")
        _mk_task(db_session, h.id, r.id, "in_progress")
        d = get_dashboard(db_session, u)
        assert d["pending_tasks"] == 1
        assert d["in_progress_tasks"] == 2

    def test_completed_today(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = _mk_room(db_session, h.id, "101")
        _mk_task(db_session, h.id, r.id, "completed")
        d = get_dashboard(db_session, u)
        assert d["completed_tasks_today"] >= 1

    def test_hotel_isolation(self, db_session):
        h1 = _mk_hotel(db_session, "H1"); h2 = _mk_hotel(db_session, "H2")
        u1 = _mk_user(db_session, h1.id)
        _mk_room(db_session, h1.id, "A1")
        _mk_room(db_session, h2.id, "B1")
        _mk_room(db_session, h2.id, "B2")
        d = get_dashboard(db_session, u1)
        assert d["total_rooms"] == 1  # only H1's room


# ===========================================================================
# History
# ===========================================================================

class TestHistory:
    def test_empty(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        out = get_history(db_session, u)
        assert out["count"] == 0
        assert out["items"] == []

    def test_only_housekeeping_events(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        from backend.app.audit.service import record_event
        record_event(db_session, event_type="housekeeping.task_created",
                     actor_user=u, hotel_id=h.id)
        record_event(db_session, event_type="reception.checked_out",
                     actor_user=u, hotel_id=h.id)
        record_event(db_session, event_type="confirmation.created",
                     actor_user=u, hotel_id=h.id)
        db_session.commit()
        out = get_history(db_session, u)
        assert out["count"] == 1
        assert out["items"][0]["event_type"] == "housekeeping.task_created"

    def test_hotel_isolation(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        from backend.app.audit.service import record_event
        record_event(db_session, event_type="housekeeping.task_created",
                     actor_user=u1, hotel_id=h2.id)  # different hotel!
        db_session.commit()
        out = get_history(db_session, u1)
        assert out["count"] == 0

    def test_resource_ref_filter(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        from backend.app.audit.service import record_event
        record_event(db_session, event_type="housekeeping.task_created",
                     actor_user=u, hotel_id=h.id,
                     resource_type="housekeeping_task", resource_ref="1")
        record_event(db_session, event_type="housekeeping.task_created",
                     actor_user=u, hotel_id=h.id,
                     resource_type="housekeeping_task", resource_ref="2")
        db_session.commit()
        out = get_history(db_session, u, resource_type="housekeeping_task",
                          resource_ref="1")
        assert out["count"] == 1
