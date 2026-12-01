"""Phase 7.3 — Action tool tests.

Covers: registration, args validation, authorization, tenant isolation,
data integrity, human-confirmation boundary.
"""
import json
from uuid import uuid4
import pytest

from backend.app.database.base import Base
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.tools.definitions import register_read_tools, register_action_tools
from backend.app.tools.executor import execute_tool_call
from backend.app.tools.parser import ParsedToolCall
from backend.app.tools.registry import tool_registry
from backend.app.tools.types import ToolCategory


@pytest.fixture(autouse=True)
def _setup(db_session):
    Base.metadata.create_all(bind=db_session.get_bind(), checkfirst=True)
    register_read_tools()
    register_action_tools()
    yield
    db_session.query(HousekeepingTask).delete()
    db_session.query(MaintenanceTask).delete()
    db_session.query(Reservation).delete()
    db_session.commit()


def _h(db, name="H"):
    h = Hotel(name=name, code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h); return h


def _u(db, hid, role="admin"):
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role=role, hotel_id=hid, is_active=True)
    db.add(u); db.commit(); db.refresh(u); return u


def _room(db, hid, num="101", status="available"):
    r = Room(hotel_id=hid, room_number=num, room_type="std",
             capacity=2, floor=1, base_price=100, currency="USD",
             status=status, is_active=True)
    db.add(r); db.commit(); db.refresh(r); return r


def _call(name, args=None):
    a = args or {}
    return ParsedToolCall(call_id="c1", name=name,
                          arguments_json=json.dumps(a), arguments=a)


class TestActionRegistration:
    ACTION_NAMES = {
        "room_status_update",
        "housekeeping_task_create",
        "housekeeping_task_update",
        "maintenance_request_create",
        "maintenance_request_update",
    }

    def test_all_five_action_tools_registered(self):
        names = {d.name for d in tool_registry.all()
                 if d.category == ToolCategory.ACTION}
        assert self.ACTION_NAMES.issubset(names)

    def test_all_action_tools_have_handlers(self):
        for d in tool_registry.all():
            if d.category == ToolCategory.ACTION:
                assert d.handler is not None, f"{d.name} no handler"
                assert d.args_model is not None, f"{d.name} no args_model"

    def test_all_action_tools_have_permission_policy(self):
        from backend.app.tools.authorizer import TOOL_PERMISSIONS
        for name in self.ACTION_NAMES:
            assert name in TOOL_PERMISSIONS, f"{name} missing policy"


class TestArgsValidation:
    def test_room_status_rejects_unknown_field(self):
        r = tool_registry.lookup("room_status_update")
        assert r.args_model.model_config["extra"] == "forbid"

    def test_room_status_rejects_invalid_status(self):
        r = tool_registry.lookup("room_status_update")
        with pytest.raises(Exception):
            r.args_model(room_number="101", status="made_up")

    def test_room_status_accepts_valid_statuses(self):
        r = tool_registry.lookup("room_status_update")
        for s in ["available", "occupied", "reserved", "maintenance", "out_of_service"]:
            assert r.args_model(room_number="101", status=s).status == s

    def test_housekeeping_create_rejects_hotel_id(self):
        r = tool_registry.lookup("housekeeping_task_create")
        with pytest.raises(Exception):
            r.args_model(room_number="101", hotel_id=999)

    def test_housekeeping_create_rejects_bad_priority(self):
        r = tool_registry.lookup("housekeeping_task_create")
        with pytest.raises(Exception):
            r.args_model(room_number="101", priority="critical")

    def test_housekeeping_update_requires_task_id(self):
        r = tool_registry.lookup("housekeeping_task_update")
        with pytest.raises(Exception):
            r.args_model(status="completed")

    def test_maintenance_create_priority_enum(self):
        r = tool_registry.lookup("maintenance_request_create")
        for p in ["low", "normal", "high", "urgent"]:
            assert r.args_model(room_number="101", priority=p).priority == p

    def test_maintenance_update_rejects_bad_status(self):
        r = tool_registry.lookup("maintenance_request_update")
        with pytest.raises(Exception):
            r.args_model(task_id=1, status="cancelled")


class TestHumanConfirmationBoundary:
    @pytest.mark.asyncio
    async def test_action_tool_rejected_by_executor(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        r = await execute_tool_call(
            _call("room_status_update",
                  {"room_number": "101", "status": "maintenance"}),
            db_session, u)
        assert r.success is False
        assert r.error.code == "forbidden_category"
        room = db_session.query(Room).filter_by(room_number="101").first()
        assert room.status == "available"

    @pytest.mark.asyncio
    async def test_read_tool_still_works(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        r = await execute_tool_call(_call("rooms_list"), db_session, u)
        assert r.success is True

    @pytest.mark.asyncio
    async def test_each_action_tool_rejected_at_executor(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        cases = [
            ("room_status_update",
             {"room_number": "101", "status": "maintenance"}),
            ("housekeeping_task_create", {"room_number": "101"}),
            ("housekeeping_task_update", {"task_id": 1}),
            ("maintenance_request_create", {"room_number": "101"}),
            ("maintenance_request_update", {"task_id": 1}),
        ]
        for name, args in cases:
            r = await execute_tool_call(_call(name, args), db_session, u)
            assert r.success is False, f"{name} should be rejected"
            assert r.error.code == "forbidden_category"


class TestAuthorization:
    def test_admin_can_authorize_room_status_update(self):
        from backend.app.tools.authorizer import authorize
        d = tool_registry.lookup("room_status_update")
        class U: role = "admin"; hotel_id = 1
        authorize(d, U())

    def test_manager_can_authorize_maintenance_create(self):
        from backend.app.tools.authorizer import authorize
        d = tool_registry.lookup("maintenance_request_create")
        class U: role = "manager"; hotel_id = 1
        authorize(d, U())

    def test_guest_cannot_authorize_room_status_update(self):
        from backend.app.tools.authorizer import authorize
        from backend.app.tools.exceptions import ToolAuthorizationError
        d = tool_registry.lookup("room_status_update")
        class U: role = "guest"; hotel_id = 1
        with pytest.raises(ToolAuthorizationError):
            authorize(d, U())

    def test_global_user_cannot_authorize_any_action(self):
        from backend.app.tools.authorizer import authorize
        from backend.app.tools.exceptions import ToolAuthorizationError
        class U: role = "admin"; hotel_id = None
        for name in ["room_status_update", "housekeeping_task_create",
                     "maintenance_request_create"]:
            with pytest.raises(ToolAuthorizationError):
                authorize(tool_registry.lookup(name), U())


class TestRoomStatusHandler:
    def test_update_succeeds(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101", "available")
        from backend.app.tools.definitions.actions import handle_room_status_update
        result = handle_room_status_update(db_session, u, "101", "maintenance")
        assert result["updated"] is True
        assert result["previous_status"] == "available"
        assert result["status"] == "maintenance"
        room = db_session.query(Room).filter_by(room_number="101").first()
        assert room.status == "maintenance"

    def test_update_nonexistent(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        from backend.app.tools.definitions.actions import handle_room_status_update
        result = handle_room_status_update(db_session, u, "999", "occupied")
        assert result["updated"] is False
        assert result["reason"] == "room_not_found"

    def test_update_cross_hotel_rejected(self, db_session):
        h1 = _h(db_session, "H1"); h2 = _h(db_session, "H2")
        u1 = _u(db_session, h1.id)
        _room(db_session, h2.id, "H2-ONLY", "available")
        from backend.app.tools.definitions.actions import handle_room_status_update
        result = handle_room_status_update(db_session, u1, "H2-ONLY", "occupied")
        assert result["updated"] is False
        room = db_session.query(Room).filter_by(room_number="H2-ONLY").first()
        assert room.status == "available"


class TestHousekeepingHandlers:
    def test_create_succeeds(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        from backend.app.tools.definitions.actions import handle_housekeeping_task_create
        result = handle_housekeeping_task_create(
            db_session, u, room_number="101", priority="high",
            notes="clean bathroom")
        assert result["created"] is True
        assert result["priority"] == "high"
        task = db_session.query(HousekeepingTask).filter_by(id=result["task_id"]).first()
        assert task is not None and task.hotel_id == h.id

    def test_create_cross_hotel_room_rejected(self, db_session):
        h1 = _h(db_session); h2 = _h(db_session)
        u1 = _u(db_session, h1.id)
        _room(db_session, h2.id, "H2-ROOM")
        from backend.app.tools.definitions.actions import handle_housekeeping_task_create
        result = handle_housekeeping_task_create(db_session, u1, room_number="H2-ROOM", priority="normal")
        assert result["created"] is False
        assert result["reason"] == "room_not_found"

    def test_update_succeeds(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        task = HousekeepingTask(hotel_id=h.id, room_id=r.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit(); db_session.refresh(task)
        from backend.app.tools.definitions.actions import handle_housekeeping_task_update
        result = handle_housekeeping_task_update(
            db_session, u, task.id, "completed", "high", None, None)
        assert result["updated"] is True
        db_session.refresh(task)
        assert task.status == "completed" and task.priority == "high"

    def test_update_cross_hotel_rejected(self, db_session):
        h1 = _h(db_session); h2 = _h(db_session)
        u1 = _u(db_session, h1.id)
        r2 = _room(db_session, h2.id, "H2-ROOM")
        task2 = HousekeepingTask(hotel_id=h2.id, room_id=r2.id,
                                  status="pending", priority="normal")
        db_session.add(task2); db_session.commit(); db_session.refresh(task2)
        from backend.app.tools.definitions.actions import handle_housekeeping_task_update
        result = handle_housekeeping_task_update(
            db_session, u1, task2.id, "completed", None, None, None)
        assert result["updated"] is False
        db_session.refresh(task2)
        assert task2.status == "pending"

    def test_update_invalid_assignee_rejected(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        task = HousekeepingTask(hotel_id=h.id, room_id=r.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit(); db_session.refresh(task)
        from backend.app.tools.definitions.actions import handle_housekeeping_task_update
        result = handle_housekeeping_task_update(
            db_session, u, task.id, None, None, 999999, None)
        assert result["updated"] is False
        assert result["reason"] == "invalid_assignee"


class TestMaintenanceHandlers:
    def test_create_succeeds(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        _room(db_session, h.id, "101")
        from backend.app.tools.definitions.actions import handle_maintenance_request_create
        result = handle_maintenance_request_create(
            db_session, u, "101", "urgent", "AC broken")
        assert result["created"] is True
        task = db_session.query(MaintenanceTask).filter_by(id=result["task_id"]).first()
        assert task.hotel_id == h.id

    def test_update_cross_hotel_rejected(self, db_session):
        h1 = _h(db_session); h2 = _h(db_session)
        u1 = _u(db_session, h1.id)
        r2 = _room(db_session, h2.id, "H2-ROOM")
        task2 = MaintenanceTask(hotel_id=h2.id, room_id=r2.id,
                                 status="pending", priority="normal")
        db_session.add(task2); db_session.commit(); db_session.refresh(task2)
        from backend.app.tools.definitions.actions import handle_maintenance_request_update
        result = handle_maintenance_request_update(
            db_session, u1, task2.id, "completed", None, None, None)
        assert result["updated"] is False
        db_session.refresh(task2)
        assert task2.status == "pending"


class TestDataIntegrity:
    def test_room_update_does_not_change_other_fields(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101", "available")
        original_type = r.room_type
        original_capacity = r.capacity
        from backend.app.tools.definitions.actions import handle_room_status_update
        handle_room_status_update(db_session, u, "101", "maintenance")
        db_session.refresh(r)
        assert r.room_type == original_type
        assert r.capacity == original_capacity
        assert r.status == "maintenance"

    def test_housekeeping_update_does_not_change_room_id(self, db_session):
        h = _h(db_session); u = _u(db_session, h.id)
        r = _room(db_session, h.id, "101")
        task = HousekeepingTask(hotel_id=h.id, room_id=r.id,
                                 status="pending", priority="normal")
        db_session.add(task); db_session.commit(); db_session.refresh(task)
        original_room_id = task.room_id
        from backend.app.tools.definitions.actions import handle_housekeeping_task_update
        handle_housekeeping_task_update(
            db_session, u, task.id, "in_progress", None, None, None)
        db_session.refresh(task)
        assert task.room_id == original_room_id
        assert task.status == "in_progress"
