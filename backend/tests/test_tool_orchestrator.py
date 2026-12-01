"""Phase 7.2 — Orchestrator tests (no DB; fake provider)."""
import pytest

from backend.app.ai.exceptions import OpenRouterError
from backend.app.tools.orchestrator import orchestrate_chat


class _FakeClient:
    def __init__(self, responses):
        self._q = list(responses)
        self.call_count = 0
        self.last_messages = None
        self.last_kwargs = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def chat_completion(self, messages, **kw):
        if not self._q:
            raise OpenRouterError("no more canned responses")
        self.call_count += 1
        self.last_messages = messages
        self.last_kwargs = kw
        return self._q.pop(0)


def _user(role="admin", hotel_id=1):
    class _U: pass
    u = _U(); u.role = role; u.hotel_id = hotel_id; return u


def _patch_client(monkeypatch, fake):
    monkeypatch.setattr(
        "backend.app.tools.orchestrator.OpenRouterClient",
        lambda: fake,
    )


class TestOrdinary:
    @pytest.mark.asyncio
    async def test_no_tool_calls(self, monkeypatch):
        fake = _FakeClient([{
            "choices": [{"message": {"role": "assistant", "content": "hi"}}],
            "model": "m",
        }])
        _patch_client(monkeypatch, fake)
        content, model = await orchestrate_chat(
            [{"role": "user", "content": "hi"}], _user(), None)
        assert content == "hi" and model == "m"
        assert fake.call_count == 1

    @pytest.mark.asyncio
    async def test_tools_included_in_request(self, monkeypatch):
        fake = _FakeClient([{
            "choices": [{"message": {"role": "assistant", "content": "ok"}}],
            "model": "m",
        }])
        _patch_client(monkeypatch, fake)
        await orchestrate_chat(
            [{"role": "user", "content": "hi"}], _user(), None)
        assert "tools" in fake.last_kwargs
        assert fake.last_kwargs["tools"]
        assert fake.last_kwargs["tool_choice"] == "auto"


class TestToolRound:
    @pytest.mark.asyncio
    async def test_single_tool_call_round_trip(self, monkeypatch):
        tc = {"id": "c1", "type": "function",
              "function": {"name": "rooms_list", "arguments": "{}"}}
        first = {"choices": [{"message": {
            "role": "assistant", "content": None, "tool_calls": [tc],
        }}], "model": "m"}
        second = {"choices": [{"message": {
            "role": "assistant", "content": "You have rooms.",
        }}], "model": "m"}
        fake = _FakeClient([first, second])
        _patch_client(monkeypatch, fake)
        content, _ = await orchestrate_chat(
            [{"role": "user", "content": "how many rooms?"}],
            _user(), None)
        assert "rooms" in content.lower()
        assert fake.call_count == 2
        roles = [m.get("role") for m in fake.last_messages]
        assert "tool" in roles

    @pytest.mark.asyncio
    async def test_multiple_tool_calls_in_one_turn(self, monkeypatch):
        tc1 = {"id": "c1", "type": "function",
               "function": {"name": "rooms_list", "arguments": "{}"}}
        tc2 = {"id": "c2", "type": "function",
               "function": {"name": "room_get",
                            "arguments": '{"room_number":"1"}'}}
        first = {"choices": [{"message": {
            "role": "assistant", "content": None, "tool_calls": [tc1, tc2],
        }}], "model": "m"}
        second = {"choices": [{"message": {
            "role": "assistant", "content": "done",
        }}], "model": "m"}
        fake = _FakeClient([first, second])
        _patch_client(monkeypatch, fake)
        content, _ = await orchestrate_chat(
            [{"role": "user", "content": "q"}], _user(), None)
        assert content == "done"
        tool_msgs = [m for m in fake.last_messages if m.get("role") == "tool"]
        assert len(tool_msgs) == 2


class TestLimits:
    @pytest.mark.asyncio
    async def test_infinite_loop_stopped(self, monkeypatch):
        tc = {"id": "c1", "type": "function",
              "function": {"name": "rooms_list", "arguments": "{}"}}
        loop = {"choices": [{"message": {
            "role": "assistant", "content": None, "tool_calls": [tc],
        }}], "model": "m"}
        fake = _FakeClient([loop] * 20)
        _patch_client(monkeypatch, fake)
        with pytest.raises(OpenRouterError):
            await orchestrate_chat(
                [{"role": "user", "content": "q"}], _user(), None)

    @pytest.mark.asyncio
    async def test_too_many_calls_in_one_response(self, monkeypatch):
        calls = [
            {"id": f"c{i}", "type": "function",
             "function": {"name": "rooms_list", "arguments": "{}"}}
            for i in range(10)
        ]
        first = {"choices": [{"message": {
            "role": "assistant", "content": None, "tool_calls": calls,
        }}], "model": "m"}
        fake = _FakeClient([first])
        _patch_client(monkeypatch, fake)
        with pytest.raises(OpenRouterError):
            await orchestrate_chat(
                [{"role": "user", "content": "q"}], _user(), None)


class TestProviderFailure:
    @pytest.mark.asyncio
    async def test_provider_error_propagates(self, monkeypatch):
        class _Bad:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def chat_completion(self, messages, **kw):
                raise OpenRouterError("provider down")
        monkeypatch.setattr(
            "backend.app.tools.orchestrator.OpenRouterClient",
            lambda: _Bad(),
        )
        with pytest.raises(OpenRouterError):
            await orchestrate_chat(
                [{"role": "user", "content": "hi"}], _user(), None)


class TestEmptyContent:
    @pytest.mark.asyncio
    async def test_empty_content_raises(self, monkeypatch):
        fake = _FakeClient([{
            "choices": [{"message": {"role": "assistant", "content": "   "}}],
            "model": "m",
        }])
        _patch_client(monkeypatch, fake)
        with pytest.raises(OpenRouterError):
            await orchestrate_chat(
                [{"role": "user", "content": "hi"}], _user(), None)
