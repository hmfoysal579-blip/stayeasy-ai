"""Phase 8.2 — Housekeeping API endpoint tests."""
from uuid import uuid4
import pytest

from backend.app.database.models.audit_log import AuditLog
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


@pytest.fixture(autouse=True)
def _cleanup(db_session):
    yield
    db_session.query(AuditLog).delete()
    db_session.query(HousekeepingTask).delete()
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


def _mk_room(db, hid, num="101"):
    r = Room(hotel_id=hid, room_number=num, room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status="available", is_active=True)
    db.add(r); db.commit(); db.refresh(r); return r


def _headers(u):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(u.id)})}"}


# ===========================================================================
# Auth + permissions
# ===========================================================================

class TestAuth:
    def test_dashboard_unauth_401(self):
        assert client.get("/api/housekeeping/dashboard").status_code in (401, 403)

    def test_dashboard_global_user_403(self, db_session):
        u = _mk_user(db_session, None, role="admin")
        r = client.get("/api/housekeeping/dashboard", headers=_headers(u))
        assert r.status_code == 403

    def test_dashboard_reception_denied(self, db_session):
        h = _mk_hotel(db_session)
        u = _mk_user(db_session, h.id, role="reception")
        r = client.get("/api/housekeeping/dashboard", headers=_headers(u))
        assert r.status_code == 403

    def test_dashboard_housekeeping_allowed(self, db_session):
        h = _mk_hotel(db_session)
        u = _mk_user(db_session, h.id, role="housekeeping")
        r = client.get("/api/housekeeping/dashboard", headers=_headers(u))
        assert r.status_code == 200

    def test_dashboard_admin_allowed(self, db_session):
        h = _mk_hotel(db_session)
        u = _mk_user(db_session, h.id, role="admin")
        r = client.get("/api/housekeeping/dashboard", headers=_headers(u))
        assert r.status_code == 200


# ===========================================================================
# Dashboard endpoint
# ===========================================================================

class TestDashboardEndpoint:
    def test_returns_expected_shape(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        r = client.get("/api/housekeeping/dashboard", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        for k in ["total_rooms", "rooms_requiring_cleaning", "rooms_being_cleaned",
                  "rooms_clean_ready", "rooms_out_of_service", "pending_tasks",
                  "in_progress_tasks", "completed_tasks_today", "overdue_tasks", "as_of"]:
            assert k in body

    def test_counts_reflect_db(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        _mk_room(db_session, h.id, "101")
        _mk_room(db_session, h.id, "102")
        r = client.get("/api/housekeeping/dashboard", headers=_headers(u))
        assert r.json()["total_rooms"] == 2


# ===========================================================================
# POST creates task + audit
# ===========================================================================

class TestCreateTaskAudit:
    def test_create_writes_audit(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id, "101")
        r = client.post("/api/housekeeping", headers=_headers(u),
                        json={"hotel_id": h.id, "room_id": room.id,
                              "status": "pending", "priority": "normal"})
        assert r.status_code == 201
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "housekeeping.task_created" in events

    def test_cross_hotel_create_rejected(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id)
        room2 = _mk_room(db_session, h2.id)
        r = client.post("/api/housekeeping", headers=_headers(u1),
                        json={"hotel_id": h2.id, "room_id": room2.id})
        assert r.status_code == 404


# ===========================================================================
# PUT audit events
# ===========================================================================

class TestUpdateAudit:
    def test_status_completed_emits_event(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id)
        task = HousekeepingTask(hotel_id=h.id, room_id=room.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit(); db_session.refresh(task)
        r = client.put(f"/api/housekeeping/{task.id}", headers=_headers(u),
                       json={"status": "completed"})
        assert r.status_code == 200
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "housekeeping.task_completed" in events

    def test_assignment_change_emits_event(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        assignee = _mk_user(db_session, h.id, role="housekeeping")
        room = _mk_room(db_session, h.id)
        task = HousekeepingTask(hotel_id=h.id, room_id=room.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit(); db_session.refresh(task)
        r = client.put(f"/api/housekeeping/{task.id}", headers=_headers(u),
                       json={"assigned_user_id": assignee.id})
        assert r.status_code == 200
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "housekeeping.task_assigned" in events

    def test_no_audit_when_no_relevant_change(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id)
        task = HousekeepingTask(hotel_id=h.id, room_id=room.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit(); db_session.refresh(task)
        # update only priority — no completed/assigned audit
        r = client.put(f"/api/housekeeping/{task.id}", headers=_headers(u),
                       json={"priority": "high"})
        assert r.status_code == 200
        events = [a.event_type for a in db_session.query(AuditLog).all()]
        assert "housekeeping.task_completed" not in events
        assert "housekeeping.task_assigned" not in events


# ===========================================================================
# Task history endpoint
# ===========================================================================

class TestTaskHistory:
    def test_returns_task_events(self, db_session):
        h = _mk_hotel(db_session); u = _mk_user(db_session, h.id)
        room = _mk_room(db_session, h.id)
        r_create = client.post("/api/housekeeping", headers=_headers(u),
                                json={"hotel_id": h.id, "room_id": room.id})
        task_id = r_create.json()["id"]
        r = client.get(f"/api/housekeeping/{task_id}/history", headers=_headers(u))
        assert r.status_code == 200
        body = r.json()
        assert body["count"] >= 1
        assert all(i["event_type"].startswith("housekeeping.") for i in body["items"])

    def test_cross_hotel_404(self, db_session):
        h1 = _mk_hotel(db_session); h2 = _mk_hotel(db_session)
        u1 = _mk_user(db_session, h1.id); u2 = _mk_user(db_session, h2.id)
        room2 = _mk_room(db_session, h2.id)
        task2 = HousekeepingTask(hotel_id=h2.id, room_id=room2.id,
                                  status="pending", priority="normal")
        db_session.add(task2); db_session.commit(); db_session.refresh(task2)
        r = client.get(f"/api/housekeeping/{task2.id}/history", headers=_headers(u1))
        assert r.status_code == 404

    def test_unauth_401(self, db_session):
        h = _mk_hotel(db_session)
        room = _mk_room(db_session, h.id)
        task = HousekeepingTask(hotel_id=h.id, room_id=room.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit()
        r = client.get(f"/api/housekeeping/{task.id}/history")
        assert r.status_code in (401, 403)
