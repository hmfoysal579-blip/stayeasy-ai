"""Step 4.3 — Chat API tests.

All provider calls are mocked via a FakeClient that replaces
OpenRouterClient inside the chat endpoint module. No real network.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status

from backend.app.ai.exceptions import (
    OpenRouterAuthError,
    OpenRouterConfigError,
    OpenRouterConnectionError,
    OpenRouterDisabledError,
    OpenRouterError,
    OpenRouterRateLimitError,
    OpenRouterResponseError,
    OpenRouterServerError,
    OpenRouterTimeoutError,
)
from .conftest import client


# ---------------------------------------------------------------------------
# Fake client + fixture
# ---------------------------------------------------------------------------

class FakeClient:
    """Replaces OpenRouterClient in the chat endpoint module during tests."""

    response: dict | None = None
    exc: Exception | None = None
    last_messages: list | None = None
    last_kwargs: dict | None = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def chat_completion(self, messages, **kwargs):
        FakeClient.last_messages = messages
        FakeClient.last_kwargs = kwargs
        if self.__class__.exc is not None:
            raise self.__class__.exc
        return self.__class__.response


@pytest.fixture(autouse=True)
def reset_fake_client():
    FakeClient.response = None
    FakeClient.exc = None
    FakeClient.last_messages = None
    FakeClient.last_kwargs = None
    yield


@pytest.fixture
def patch_client(monkeypatch):
    """Replace OpenRouterClient in the chat endpoint module."""
    import backend.app.api.chat as chat_mod
    monkeypatch.setattr(chat_mod, "OpenRouterClient", FakeClient)
    return FakeClient


def _ok_response(content="hello back", model="actual-model"):
    return {"choices": [{"message": {"content": content, "role": "assistant"}}],
            "model": model}


# ===========================================================================
# 1-2. Authentication
# ===========================================================================

class TestAuthentication:
    def test_no_auth_401(self):
        r = client.post("/api/chat", json={"message": "hi"})
        assert r.status_code == 401

    def test_invalid_token_401(self):
        r = client.post(
            "/api/chat",
            json={"message": "hi"},
            headers={"Authorization": "Bearer not-a-valid-token"},
        )
        assert r.status_code == 401


# ===========================================================================
# 3-7. Message validation
# ===========================================================================

class TestMessageValidation:
    def test_empty_message_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": ""}, headers=headers_admin)
        assert r.status_code == 422

    def test_whitespace_only_message_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": "     "}, headers=headers_admin)
        assert r.status_code == 422

    def test_newline_only_message_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": "\n\n\n"}, headers=headers_admin)
        assert r.status_code == 422

    def test_too_long_message_422(self, headers_admin):
        r = client.post(
            "/api/chat",
            json={"message": "x" * 8001},
            headers=headers_admin,
        )
        assert r.status_code == 422

    def test_missing_message_422(self, headers_admin):
        r = client.post("/api/chat", json={}, headers=headers_admin)
        assert r.status_code == 422

    def test_wrong_type_message_422(self, headers_admin):
        r = client.post("/api/chat", json={"message": 123}, headers=headers_admin)
        assert r.status_code == 422


# ===========================================================================
# 8-13. Success path
# ===========================================================================

class TestSuccess:
    def test_success_200(self, headers_admin, patch_client):
        patch_client.response = _ok_response()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 200

    def test_success_response_fields(self, headers_admin, patch_client):
        patch_client.response = _ok_response(content="ai says hi", model="m")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        body = r.json()
        assert body["response"] == "ai says hi"
        assert "provider" in body
        assert "model" in body

    def test_success_provider_matches_config(self, headers_admin, patch_client):
        from backend.app.config.settings import settings
        patch_client.response = _ok_response()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.json()["provider"] == settings.ai_provider

    def test_success_model_from_provider_response(self, headers_admin, patch_client):
        patch_client.response = _ok_response(model="actual-model-from-provider")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.json()["model"] == "actual-model-from-provider"

    def test_success_message_stripped_before_send(self, headers_admin, patch_client):
        patch_client.response = _ok_response()
        client.post("/api/chat", json={"message": "   hello world   "}, headers=headers_admin)
        user_msgs = [m for m in patch_client.last_messages if m["role"] == "user"]
        assert user_msgs == [{"role": "user", "content": "hello world"}]

    def test_message_passed_to_client(self, headers_admin, patch_client):
        patch_client.response = _ok_response()
        client.post("/api/chat", json={"message": "test message"}, headers=headers_admin)
        user_msgs = [m for m in patch_client.last_messages if m["role"] == "user"]
        assert user_msgs == [{"role": "user", "content": "test message"}]


# ===========================================================================
# 14-22. Provider errors → HTTP status mapping
# ===========================================================================

class TestProviderErrorMapping:
    def test_disabled_503(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterDisabledError("AI disabled")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 503

    def test_config_error_503(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterConfigError("config missing")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 503

    def test_auth_error_502(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterAuthError("auth failed")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502

    def test_rate_limit_503(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterRateLimitError("rate limit")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 503

    def test_server_error_502(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterServerError("upstream 500")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502

    def test_connection_error_503(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterConnectionError("cannot connect")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 503

    def test_timeout_504(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterTimeoutError("timed out")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 504

    def test_response_error_502(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterResponseError("malformed")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502

    def test_generic_openrouter_error_500(self, headers_admin, patch_client):
        patch_client.exc = OpenRouterError("base error")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 500

    def test_unexpected_exception_500(self, headers_admin, patch_client):
        patch_client.exc = RuntimeError("something broke")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 500
        # Should not leak the internal exception text
        body = r.text.lower()
        assert "something broke" not in body
        assert "runtimeerror" not in body


# ===========================================================================
# 23-25. Malformed provider responses (client succeeded, extraction failed)
# ===========================================================================

class TestMalformedProviderResponse:
    def test_empty_choice_dict_502(self, headers_admin, patch_client):
        patch_client.response = {"choices": [{}]}
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502

    def test_empty_content_502(self, headers_admin, patch_client):
        patch_client.response = {"choices": [{"message": {"content": ""}}]}
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502

    def test_whitespace_content_502(self, headers_admin, patch_client):
        patch_client.response = {"choices": [{"message": {"content": "   "}}]}
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502

    def test_non_string_content_502(self, headers_admin, patch_client):
        patch_client.response = {"choices": [{"message": {"content": 123}}]}
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        assert r.status_code == 502


# ===========================================================================
# 26-28. Secret leakage prevention
# ===========================================================================

class TestSecretLeakage:
    def test_success_no_secret_in_response(self, headers_admin, patch_client):
        from backend.app.config.settings import settings
        key = settings.ai_api_key.get_secret_value()
        patch_client.response = _ok_response()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        if key:
            assert key not in r.text

    def test_error_no_secret_in_response(self, headers_admin, patch_client):
        from backend.app.config.settings import settings
        key = settings.ai_api_key.get_secret_value()
        patch_client.exc = OpenRouterAuthError("auth failed")
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        if key:
            assert key not in r.text

    def test_response_does_not_expose_config_object(self, headers_admin, patch_client):
        patch_client.response = _ok_response()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_admin)
        body = r.text.lower()
        for leak in ("ai_api_key", "secretstr", "authorization", "bearer"):
            assert leak not in body


# ===========================================================================
# 29-30. Router registration + auth gate behavior
# ===========================================================================

class TestRouterAndAuth:
    def test_route_exists(self):
        # POST to /api/chat without auth must be 401, not 404
        r = client.post("/api/chat", json={"message": "hi"})
        assert r.status_code == 401
        assert r.status_code != 404

    def test_any_authenticated_user_can_call(self, headers_guest, patch_client):
        """No chat.* permission exists — any authenticated user may call."""
        patch_client.response = _ok_response()
        r = client.post("/api/chat", json={"message": "hi"}, headers=headers_guest)
        assert r.status_code == 200
