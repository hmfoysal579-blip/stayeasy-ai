"""Step 5.1 — Conversation storage tests.

Covers: conversation creation via chat, message persistence, ownership,
hotel isolation, provider failure behavior, GET endpoints, response safety,
input validation, round-trip, and Steps 4.4/4.5 preservation.

All provider calls are mocked via FakeClient. No real network.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from uuid import uuid4
import pytest
from sqlalchemy.orm import Session

from backend.app.ai.exceptions import (
    OpenRouterAuthError,
    OpenRouterDisabledError,
    OpenRouterResponseError,
    OpenRouterServerError,
)
from backend.app.ai.prompts import STAYEASY_SYSTEM_PROMPT
from backend.app.ai.context import CONTEXT_MARKER
from backend.app.database.models.conversation import Conversation
from backend.app.database.models.message import Message
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.user import User
from backend.app.security import hash_password
from backend.app.security.token import create_access_token
from .conftest import client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _headers_for(user):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


def _make_hotel(db, name=None):
    h = Hotel(
        name=name or f"H-{uuid4().hex[:6]}",
        code=f"C-{uuid4().hex[:8]}",
        is_active=True,
    )
    db.add(h); db.commit(); db.refresh(h)
    return h


def _make_scoped_user(db, hotel_id=None, role="reception"):
    u = User(
        username=f"u_{uuid4().hex[:8]}",
        email=f"u_{uuid4().hex[:8]}@t.test",
        hashed_password=hash_password("x"),
        full_name="U",
        role=role,
        hotel_id=hotel_id,
        is_active=True,
    )
    db.add(u); db.commit(); db.refresh(u)
    return u


class FakeClient:
    response = None
    exc = None
    last_messages = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def chat_completion(self, messages, **kwargs):
        FakeClient.last_messages = messages
        if self.__class__.exc is not None:
            raise self.__class__.exc
        return self.__class__.response


@pytest.fixture(autouse=True)
def reset_fake():
    FakeClient.response = None
    FakeClient.exc = None
    FakeClient.last_messages = None
    yield


@pytest.fixture
def patch_client(monkeypatch):
    import backend.app.api.chat as chat_mod
    monkeypatch.setattr(chat_mod, "OpenRouterClient", FakeClient)
    return FakeClient


def _ok(content="ok", model="test-model"):
    return {"choices": [{"message": {"content": content}}], "model": model}


# ===========================================================================
# Conversation creation via chat (3)
# ===========================================================================

class TestCreateViaChat:
    def test_no_conversation_id_creates_one(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        r = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u))
        assert r.status_code == 200
        cid = r.json()["conversation_id"]
        assert isinstance(cid, int) and cid > 0
        assert db_session.query(Conversation).filter(Conversation.id == cid).count() == 1

    def test_response_always_includes_conversation_id(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        body = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u)).json()
        assert "conversation_id" in body
        assert isinstance(body["conversation_id"], int)

    def test_with_existing_id_appends(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "1"}, headers=_headers_for(u)).json()["conversation_id"]
        r = client.post("/api/chat", json={"message": "2", "conversation_id": cid}, headers=_headers_for(u))
        assert r.status_code == 200
        assert r.json()["conversation_id"] == cid
        # Only one conversation, two user + two assistant messages
        assert db_session.query(Conversation).count() == 1
        assert db_session.query(Message).filter(Message.conversation_id == cid).count() == 4


# ===========================================================================
# Message persistence (5)
# ===========================================================================

class TestPersistence:
    def test_user_message_persisted(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hello"}, headers=_headers_for(u)).json()["conversation_id"]
        msgs = db_session.query(Message).filter(Message.conversation_id == cid).all()
        user_msgs = [m for m in msgs if m.role == "user"]
        assert len(user_msgs) == 1
        assert user_msgs[0].content == "hello"

    def test_assistant_message_persisted(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok(content="ai reply")
        cid = client.post("/api/chat", json={"message": "q"}, headers=_headers_for(u)).json()["conversation_id"]
        asst = db_session.query(Message).filter(
            Message.conversation_id == cid, Message.role == "assistant"
        ).all()
        assert len(asst) == 1
        assert asst[0].content == "ai reply"

    def test_ordering_user_before_assistant(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "q"}, headers=_headers_for(u)).json()["conversation_id"]
        msgs = db_session.query(Message).filter(Message.conversation_id == cid).order_by(Message.id).all()
        assert [m.role for m in msgs] == ["user", "assistant"]

    def test_messages_linked_to_conversation(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "q"}, headers=_headers_for(u)).json()["conversation_id"]
        count = db_session.query(Message).filter(Message.conversation_id == cid).count()
        assert count == 2

    def test_second_turn_adds_two_messages(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "q1"}, headers=_headers_for(u)).json()["conversation_id"]
        client.post("/api/chat", json={"message": "q2", "conversation_id": cid}, headers=_headers_for(u))
        count = db_session.query(Message).filter(Message.conversation_id == cid).count()
        assert count == 4


# ===========================================================================
# Cross-user access (3)
# ===========================================================================

class TestCrossUser:
    def test_list_returns_only_own(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u_a = _make_scoped_user(db_session, h.id)
        u_b = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        client.post("/api/chat", json={"message": "a"}, headers=_headers_for(u_a))
        r = client.get("/api/conversations", headers=_headers_for(u_b))
        assert r.status_code == 200
        assert r.json() == []

    def test_get_others_404(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u_a = _make_scoped_user(db_session, h.id)
        u_b = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "a"}, headers=_headers_for(u_a)).json()["conversation_id"]
        r = client.get(f"/api/conversations/{cid}", headers=_headers_for(u_b))
        assert r.status_code == 404

    def test_append_to_others_404(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u_a = _make_scoped_user(db_session, h.id)
        u_b = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "a"}, headers=_headers_for(u_a)).json()["conversation_id"]
        r = client.post("/api/chat", json={"message": "b", "conversation_id": cid}, headers=_headers_for(u_b))
        assert r.status_code == 404


# ===========================================================================
# Cross-hotel (2)
# ===========================================================================

class TestCrossHotel:
    def test_list_excludes_other_hotel(self, db_session, patch_client):
        h_a = _make_hotel(db_session, name="HA")
        h_b = _make_hotel(db_session, name="HB")
        u_a = _make_scoped_user(db_session, h_a.id)
        u_b = _make_scoped_user(db_session, h_b.id)
        patch_client.response = _ok()
        client.post("/api/chat", json={"message": "a"}, headers=_headers_for(u_a))
        r = client.get("/api/conversations", headers=_headers_for(u_b))
        assert r.json() == []

    def test_append_cross_hotel_404(self, db_session, patch_client):
        h_a = _make_hotel(db_session, name="HA")
        h_b = _make_hotel(db_session, name="HB")
        u_a = _make_scoped_user(db_session, h_a.id)
        u_b = _make_scoped_user(db_session, h_b.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "a"}, headers=_headers_for(u_a)).json()["conversation_id"]
        r = client.post("/api/chat", json={"message": "b", "conversation_id": cid}, headers=_headers_for(u_b))
        assert r.status_code == 404


# ===========================================================================
# Global users (2)
# ===========================================================================

class TestGlobalUsers:
    def test_global_user_creates_conversation(self, db_session, patch_client, headers_admin):
        patch_client.response = _ok()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 200
        cid = r.json()["conversation_id"]
        conv = db_session.query(Conversation).filter(Conversation.id == cid).first()
        assert conv is not None
        assert conv.hotel_id is None

    def test_global_user_lists_own(self, patch_client, headers_admin):
        patch_client.response = _ok()
        client.post("/api/chat", json={"message": "a"}, headers=headers_admin)
        r = client.get("/api/conversations", headers=headers_admin)
        assert r.status_code == 200
        assert len(r.json()) >= 1


# ===========================================================================
# Chat backward compat (2)
# ===========================================================================

class TestBackwardCompat:
    def test_message_only_request_works(self, headers_admin, patch_client):
        patch_client.response = _ok()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 200

    def test_response_has_all_four_fields(self, headers_admin, patch_client):
        patch_client.response = _ok()
        body = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin).json()
        assert set(body.keys()) == {"response", "provider", "model", "conversation_id", "sources", "evidence_status", "pending_confirmations"}


# ===========================================================================
# Provider failure (2)
# ===========================================================================

class TestProviderFailure:
    def test_provider_error_user_message_persisted(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.exc = OpenRouterServerError("boom")
        r = client.post("/api/chat", json={"message": "keep me"}, headers=_headers_for(u))
        assert r.status_code == 502
        # Exactly 1 conversation, 1 user msg, 0 assistant msgs
        convs = db_session.query(Conversation).filter(Conversation.user_id == u.id).all()
        assert len(convs) == 1
        msgs = db_session.query(Message).filter(Message.conversation_id == convs[0].id).all()
        assert len(msgs) == 1
        assert msgs[0].role == "user"
        assert msgs[0].content == "keep me"

    def test_provider_error_no_assistant_message(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.exc = OpenRouterAuthError("bad key")
        client.post("/api/chat", json={"message": "x"}, headers=_headers_for(u))
        asst = db_session.query(Message).filter(Message.role == "assistant").all()
        assert len(asst) == 0


# ===========================================================================
# GET endpoints (7)
# ===========================================================================

class TestGetEndpoints:
    def test_list_empty(self, headers_admin):
        r = client.get("/api/conversations", headers=headers_admin)
        assert r.status_code == 200
        assert r.json() == []

    def test_list_one(self, headers_admin, patch_client):
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "x"}, headers=headers_admin).json()["conversation_id"]
        r = client.get("/api/conversations", headers=headers_admin)
        assert r.status_code == 200
        ids = [c["id"] for c in r.json()]
        assert cid in ids

    def test_list_ordered_by_updated_at_desc(self, headers_admin, patch_client):
        patch_client.response = _ok()
        id1 = client.post("/api/chat", json={"message": "a"}, headers=headers_admin).json()["conversation_id"]
        id2 = client.post("/api/chat", json={"message": "b"}, headers=headers_admin).json()["conversation_id"]
        r = client.get("/api/conversations", headers=headers_admin)
        ids = [c["id"] for c in r.json()]
        # id2 more recent → first
        assert ids.index(id2) < ids.index(id1)

    def test_list_message_count(self, headers_admin, patch_client):
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "a"}, headers=headers_admin).json()["conversation_id"]
        client.post("/api/chat", json={"message": "b", "conversation_id": cid}, headers=headers_admin)
        r = client.get("/api/conversations", headers=headers_admin)
        row = next(c for c in r.json() if c["id"] == cid)
        assert row["message_count"] == 4

    def test_detail_returns_messages_in_order(self, headers_admin, patch_client):
        patch_client.response = _ok(content="r1")
        cid = client.post("/api/chat", json={"message": "q1"}, headers=headers_admin).json()["conversation_id"]
        patch_client.response = _ok(content="r2")
        client.post("/api/chat", json={"message": "q2", "conversation_id": cid}, headers=headers_admin)
        r = client.get(f"/api/conversations/{cid}", headers=headers_admin)
        assert r.status_code == 200
        msgs = r.json()["messages"]
        assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
        assert [m["content"] for m in msgs] == ["q1", "r1", "q2", "r2"]

    def test_detail_missing_404(self, headers_admin):
        assert client.get("/api/conversations/999999", headers=headers_admin).status_code == 404

    def test_detail_cross_user_404(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u_a = _make_scoped_user(db_session, h.id)
        u_b = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "a"}, headers=_headers_for(u_a)).json()["conversation_id"]
        r = client.get(f"/api/conversations/{cid}", headers=_headers_for(u_b))
        assert r.status_code == 404


# ===========================================================================
# Response safety (2)
# ===========================================================================

class TestResponseSafety:
    def test_no_api_key_in_stored_content(self, db_session, patch_client):
        from backend.app.config.settings import settings
        key = settings.ai_api_key.get_secret_value()
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok(content="clean response")
        cid = client.post("/api/chat", json={"message": "q"}, headers=_headers_for(u)).json()["conversation_id"]
        for m in db_session.query(Message).filter(Message.conversation_id == cid):
            if key:
                assert key not in m.content

    def test_list_no_secrets(self, headers_admin, patch_client):
        patch_client.response = _ok()
        client.post("/api/chat", json={"message": "x"}, headers=headers_admin)
        r = client.get("/api/conversations", headers=headers_admin)
        text = r.text.lower()
        assert "ai_api_key" not in text
        assert "secretstr" not in text
        assert "authorization" not in text


# ===========================================================================
# Input validation (3)
# ===========================================================================

class TestValidation:
    def test_conversation_id_non_int_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": "x", "conversation_id": "abc"}, headers=headers_admin)
        assert r.status_code == 422

    def test_empty_message_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": ""}, headers=headers_admin)
        assert r.status_code == 422

    def test_too_long_message_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": "x" * 8001}, headers=headers_admin)
        assert r.status_code == 422


# ===========================================================================
# Round-trip + preservation (2)
# ===========================================================================

class TestRoundTrip:
    def test_three_turns_get_returns_six_messages(self, headers_admin, patch_client):
        cid = None
        for i in range(3):
            patch_client.response = _ok(content=f"r{i}")
            payload = {"message": f"q{i}"}
            if cid:
                payload["conversation_id"] = cid
            cid = client.post("/api/chat", json=payload, headers=headers_admin).json()["conversation_id"]
        r = client.get(f"/api/conversations/{cid}", headers=headers_admin)
        msgs = r.json()["messages"]
        assert len(msgs) == 6
        assert [m["role"] for m in msgs] == ["user", "assistant"] * 3

    def test_provider_receives_bounded_history(self, headers_admin, patch_client):
        """Step 5.2: the provider receives bounded conversation history
        (Step 5.1 behavior of no-history was the placeholder this test
        guarded before 5.2 shipped)."""
        patch_client.response = _ok(content="r1")
        cid = client.post(
            "/api/chat",
            json={"message": "q1"},
            headers=headers_admin,
        ).json()["conversation_id"]
        patch_client.response = _ok(content="r2")
        client.post(
            "/api/chat",
            json={"message": "q2", "conversation_id": cid},
            headers=headers_admin,
        )
        # Turn 2 provider array: [system, <history: q1, r1>, q2]
        # Minimum 4 messages (3 without hotel context, 4 with). For a global
        # admin user there is no hotel context, so exactly 4.
        msgs = patch_client.last_messages
        contents = [m["content"] for m in msgs]
        # q1 and r1 (completed turn 1) appear in history
        assert "q1" in contents
        assert "r1" in contents
        # q2 is the last message (current turn), exactly once
        assert msgs[-1]["role"] == "user"
        assert msgs[-1]["content"] == "q2"
        assert contents.count("q2") == 1
        # System prompt is still first
        assert msgs[0]["role"] == "system"


# ===========================================================================
# Step 5.1 finalization — Strict ownership (9 tests)
# ===========================================================================

class TestStrictOwnership:
    """A user.hotel_id change revokes access to prior-scope conversations.
    NULL matches NULL, but NULL never matches a hotel id and vice versa.
    """

    def test_same_user_same_hotel_can_list(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u))
        r = client.get("/api/conversations", headers=_headers_for(u))
        assert r.status_code == 200
        assert len(r.json()) == 1

    def test_same_user_same_hotel_can_get_detail(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u)).json()["conversation_id"]
        r = client.get(f"/api/conversations/{cid}", headers=_headers_for(u))
        assert r.status_code == 200
        assert r.json()["id"] == cid

    def test_same_user_same_hotel_can_append(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "q1"}, headers=_headers_for(u)).json()["conversation_id"]
        r = client.post("/api/chat", json={"message": "q2", "conversation_id": cid}, headers=_headers_for(u))
        assert r.status_code == 200

    def test_hotel_change_revokes_list_access(self, db_session, patch_client):
        h_a = _make_hotel(db_session, name="HA")
        h_b = _make_hotel(db_session, name="HB")
        u = _make_scoped_user(db_session, h_a.id)
        patch_client.response = _ok()
        client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u))
        # Reassign user to hotel B
        u.hotel_id = h_b.id
        db_session.commit()
        # Old conversation (hotel A) not visible
        r = client.get("/api/conversations", headers=_headers_for(u))
        assert r.status_code == 200
        assert r.json() == []

    def test_hotel_change_revokes_detail_access(self, db_session, patch_client):
        h_a = _make_hotel(db_session, name="HA")
        h_b = _make_hotel(db_session, name="HB")
        u = _make_scoped_user(db_session, h_a.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u)).json()["conversation_id"]
        u.hotel_id = h_b.id
        db_session.commit()
        r = client.get(f"/api/conversations/{cid}", headers=_headers_for(u))
        assert r.status_code == 404

    def test_hotel_change_revokes_append_access(self, db_session, patch_client):
        h_a = _make_hotel(db_session, name="HA")
        h_b = _make_hotel(db_session, name="HB")
        u = _make_scoped_user(db_session, h_a.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u)).json()["conversation_id"]
        u.hotel_id = h_b.id
        db_session.commit()
        r = client.post("/api/chat", json={"message": "more", "conversation_id": cid}, headers=_headers_for(u))
        assert r.status_code == 404

    def test_scoped_to_global_revokes_old_hotel_conv(self, db_session, patch_client):
        h = _make_hotel(db_session)
        u = _make_scoped_user(db_session, h.id)
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hi"}, headers=_headers_for(u)).json()["conversation_id"]
        # Make the user global
        u.hotel_id = None
        db_session.commit()
        r = client.get(f"/api/conversations/{cid}", headers=_headers_for(u))
        assert r.status_code == 404

    def test_global_to_scoped_revokes_old_global_conv(self, db_session, patch_client, headers_admin):
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin).json()["conversation_id"]
        # Admin fixture has hotel_id=None; simulate a scoped admin by
        # creating a new scoped user who owns the same conversation
        # impossible; instead reassign the admin fixture to a hotel
        from backend.app.database.models.user import User
        admin = db_session.query(User).filter(User.username == "test_admin").first()
        h = _make_hotel(db_session)
        admin.hotel_id = h.id
        db_session.commit()
        r = client.get(f"/api/conversations/{cid}", headers=headers_admin)
        assert r.status_code == 404

    def test_global_user_with_global_conv_still_accessible(self, headers_admin, patch_client):
        patch_client.response = _ok()
        cid = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin).json()["conversation_id"]
        r = client.get(f"/api/conversations/{cid}", headers=headers_admin)
        assert r.status_code == 200


# ===========================================================================
# Step 5.1 finalization — Pagination + ordering (6 tests)
# ===========================================================================

class TestPagination:
    def test_default_limit_no_more_than_50(self, headers_admin, patch_client):
        patch_client.response = _ok()
        for i in range(55):
            client.post("/api/chat", json={"message": f"m{i}"}, headers=headers_admin)
        r = client.get("/api/conversations", headers=headers_admin)
        assert r.status_code == 200
        assert len(r.json()) <= 50

    def test_valid_limit_respected(self, headers_admin, patch_client):
        patch_client.response = _ok()
        for i in range(10):
            client.post("/api/chat", json={"message": f"m{i}"}, headers=headers_admin)
        r = client.get("/api/conversations?limit=3", headers=headers_admin)
        assert r.status_code == 200
        assert len(r.json()) == 3

    def test_limit_200_accepted(self, headers_admin):
        r = client.get("/api/conversations?limit=200", headers=headers_admin)
        assert r.status_code == 200

    def test_limit_zero_422(self, headers_admin):
        r = client.get("/api/conversations?limit=0", headers=headers_admin)
        assert r.status_code == 422

    def test_limit_201_422(self, headers_admin):
        r = client.get("/api/conversations?limit=201", headers=headers_admin)
        assert r.status_code == 422

    def test_equal_timestamps_ordered_by_descending_id(self, db_session, headers_admin, patch_client):
        """When updated_at ties across conversations, secondary id DESC
        ordering must give a stable, deterministic list."""
        from datetime import datetime as _dt
        from backend.app.database.models.conversation import Conversation

        patch_client.response = _ok()
        cids = []
        for i in range(3):
            cid = client.post(
                "/api/chat",
                json={"message": f"m{i}"},
                headers=headers_admin,
            ).json()["conversation_id"]
            cids.append(cid)

        # Force identical updated_at via the test fixture's own session.
        fixed = _dt(2030, 1, 1, 12, 0, 0)
        for cid in cids:
            c = db_session.query(Conversation).filter(Conversation.id == cid).first()
            c.updated_at = fixed
        db_session.commit()

        r = client.get("/api/conversations", headers=headers_admin)
        assert r.status_code == 200
        ids = [c["id"] for c in r.json()]
        relevant = [i for i in ids if i in cids]
        # Tie-break must be id DESC → the highest cid appears first among ties
        assert relevant == sorted(cids, reverse=True)
