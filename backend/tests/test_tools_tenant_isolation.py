"""Phase 7.2 — Tenant isolation and PII leakage tests."""
import json
from uuid import uuid4
import pytest

from backend.app.database.base import Base
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.tools.definitions import register_read_tools
from backend.app.tools.executor import execute_tool_call
from backend.app.tools.parser import ParsedToolCall


@pytest.fixture(autouse=True)
def _ensure_tables(db_session):
    """Ensure housekeeping/maintenance tables exist (not always imported by
    conftest.py). Idempotent; also cleans up rows these tests create."""
    Base.metadata.create_all(bind=db_session.get_bind(), checkfirst=True)
    register_read_tools()
    yield
    db_session.query(HousekeepingTask).delete()
    from backend.app.database.models.maintenance_task import MaintenanceTask
    db_session.query(MaintenanceTask).delete()
    db_session.commit()


def _h(db, name="H"):
    h = Hotel(name=name, code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _u(db, hid, role="admin"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


def _room(db, hid, num="101"):
    r = Room(hotel_id=hid, room_number=num, room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status="available", is_active=True)
    db.add(r); db.commit(); db.refresh(r); return r


def _call(name, args=None):
    a = args or {}
    return ParsedToolCall(call_id="c1", name=name,
                          arguments_json=json.dumps(a), arguments=a)


class TestHotelScoping:
    @pytest.mark.asyncio
    async def test_cannot_see_other_hotel_rooms(self, db_session):
        h1 = _h(db_session, "H1"); h2 = _h(db_session, "H2")
        u1 = _u(db_session, h1.id)
        _room(db_session, h1.id, "H1-101")
        _room(db_session, h2.id, "H2-999")
        r = await execute_tool_call(_call("rooms_list"), db_session, u1)
        assert r.success is True
        nums = [x["room_number"] for x in r.output["rooms"]]
        assert "H1-101" in nums and "H2-999" not in nums

    @pytest.mark.asyncio
    async def test_room_get_cross_hotel_returns_not_found(self, db_session):
        h1 = _h(db_session); h2 = _h(db_session)
        u1 = _u(db_session, h1.id)
        _room(db_session, h2.id, "SECRET-999")
        r = await execute_tool_call(
            _call("room_get", {"room_number": "SECRET-999"}), db_session, u1)
        assert r.success is True
        assert r.output["found"] is False


class TestModelSuppliedIdentity:
    @pytest.mark.asyncio
    async def test_hotel_id_in_args_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = await execute_tool_call(
            _call("rooms_list", {"hotel_id": 999}), db_session, u)
        assert r.success is False
        assert r.error.code == "invalid_arguments"

    @pytest.mark.asyncio
    async def test_user_id_in_args_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = await execute_tool_call(
            _call("rooms_list", {"user_id": 999}), db_session, u)
        assert r.success is False


class TestGlobalUser:
    @pytest.mark.asyncio
    async def test_global_user_rejected(self, db_session):
        g = _u(db_session, None, role="admin")  # positional: hid=None
        r = await execute_tool_call(_call("rooms_list"), db_session, g)
        assert r.success is False
        assert r.error.code == "unauthorized"


class TestGuest:
    @pytest.mark.asyncio
    async def test_guest_cannot_list_reservations(self, db_session):
        h = _h(db_session); g = _u(db_session, h.id, role="guest")
        r = await execute_tool_call(
            _call("reservations_list"), db_session, g)
        assert r.success is False
        assert r.error.code == "unauthorized"


class TestNoFreeText:
    @pytest.mark.asyncio
    async def test_housekeeping_notes_omitted(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        t = HousekeepingTask(hotel_id=h.id, room_id=r.id,
                             status="pending", priority="normal",
                             notes="SENSITIVE_NOTES_TEXT")
        db_session.add(t); db_session.commit()
        res = await execute_tool_call(
            _call("housekeeping_tasks_list"), db_session, u)
        assert res.success is True
        blob = json.dumps(res.output)
        assert "SENSITIVE_NOTES_TEXT" not in blob
        assert "notes" not in blob


class TestGuestPII:
    @pytest.mark.asyncio
    async def test_reservation_has_no_guest_fields(self, db_session):
        from backend.app.database.models.guest import Guest
        h = _h(db_session); u = _u(db_session, h.id)
        room = _room(db_session, h.id, "101")
        g = Guest(hotel_id=h.id, first_name="Alice",
                  last_name="Sensitive", email="a@secret.test",
                  is_active=True)
        db_session.add(g); db_session.commit(); db_session.refresh(g)
        from datetime import date
        r = Reservation(hotel_id=h.id, guest_id=g.id, room_id=room.id,
                        arrival_date=date(2026, 1, 1),
                        departure_date=date(2026, 1, 3),
                        total_price=200, currency="USD", status="pending")
        db_session.add(r); db_session.commit()
        res = await execute_tool_call(
            _call("reservations_list"), db_session, u)
        assert res.success is True
        blob = json.dumps(res.output).lower()
        for leak in ["alice", "sensitive", "a@secret", "first_name",
                     "last_name", "email"]:
            assert leak not in blob
        # clean up reservation before teardown
        db_session.query(Reservation).delete()
        db_session.query(Guest).delete()
        db_session.commit()
