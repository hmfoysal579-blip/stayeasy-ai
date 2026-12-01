"""Phase 7.4 — Orchestrator creates confirmations for ACTION, not executes."""
import json
from uuid import uuid4
import pytest

from backend.app.database.models.hotel import Hotel
from backend.app.database.models.tool_confirmation import ToolConfirmation
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.tools.definitions import (
    register_read_tools, register_action_tools,
)
from backend.app.tools.orchestrator import orchestrate_chat
from backend.app.ai.exceptions import OpenRouterError


@pytest.fixture(autouse=True)
def _reg():
    register_read_tools(); register_action_tools()
    yield
    from .conftest import TestingSessionLocal
    s = TestingSessionLocal()
    try:
        s.query(ToolConfirmation).delete(); s.commit()
    finally:
        s.close()


def _mk(db):
    h = Hotel(name="H", code=f"C-{uuid4().hex[:8]}", is_active=True)
    db.add(h); db.commit(); db.refresh(h)
    u = User(username=f"u_{uuid4().hex[:8]}", email=f"{uuid4().hex[:8]}@t.test",
             hashed_password=hash_password("x"), full_name="U",
             role="admin", hotel_id=h.id, is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    return h, u


def _tc(name, args, cid="c1"):
    return {"id": cid, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


class _FakeClient:
    def __init__(self, responses):
        self._q = list(responses)
    async def __aenter__(self): return self
    async def __aexit__(self, *a): pass
    async def chat_completion(self, messages, **kw):
        if not self._q:
            raise OpenRouterError("no more")
        return self._q.pop(0)


class TestOrchestratorConfirmation:
    @pytest.mark.asyncio
    async def test_action_creates_confirmation_not_execution(self, db_session, monkeypatch):
        h, u = _mk(db_session)
        # Ensure the room exists but status unchanged
        from backend.app.database.models.room import Room
        r = Room(hotel_id=h.id, room_number="101", room_type="std",
                 capacity=2, floor=1, base_price=100, currency="USD",
                 status="available", is_active=True)
        db_session.add(r); db_session.commit()

        tc = _tc("room_status_update",
                  {"room_number": "101", "status": "maintenance"})
        first = {"choices": [{"message": {
            "role": "assistant", "content": None, "tool_calls": [tc],
        }}], "model": "m"}
        second = {"choices": [{"message": {
            "role": "assistant", "content": "Awaiting your approval.",
        }}], "model": "m"}
        fake = _FakeClient([first, second])
        monkeypatch.setattr(
            "backend.app.tools.orchestrator.OpenRouterClient", lambda: fake,
        )

        pending = []
        content, _ = await orchestrate_chat(
            [{"role": "user", "content": "change 101 to maintenance"}],
            u, db_session, pending_confirmations_out=pending,
        )
        assert content == "Awaiting your approval."
        assert len(pending) == 1
        assert pending[0].tool_name == "room_status_update"
        # Verify room NOT changed
        db_session.refresh(r)
        assert r.status == "available"
        # Verify confirmation exists in pending state
        db_session.expire_all()
        assert db_session.query(ToolConfirmation).count() == 1
        c = db_session.query(ToolConfirmation).first()
        assert c.status == "pending"

    @pytest.mark.asyncio
    async def test_read_tool_passes_through(self, db_session, monkeypatch):
        h, u = _mk(db_session)
        from backend.app.database.models.room import Room
        r = Room(hotel_id=h.id, room_number="101", room_type="std",
                 capacity=2, floor=1, base_price=100, currency="USD",
                 status="available", is_active=True)
        db_session.add(r); db_session.commit()

        tc = _tc("rooms_list", {})
        first = {"choices": [{"message": {
            "role": "assistant", "content": None, "tool_calls": [tc],
        }}], "model": "m"}
        second = {"choices": [{"message": {
            "role": "assistant", "content": "1 room.",
        }}], "model": "m"}
        fake = _FakeClient([first, second])
        monkeypatch.setattr(
            "backend.app.tools.orchestrator.OpenRouterClient", lambda: fake,
        )

        pending = []
        content, _ = await orchestrate_chat(
            [{"role": "user", "content": "how many rooms"}],
            u, db_session, pending_confirmations_out=pending,
        )
        assert "1 room" in content
        assert len(pending) == 0
        assert db_session.query(ToolConfirmation).count() == 0
