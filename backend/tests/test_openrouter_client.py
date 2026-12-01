"""Step 4.2 — OpenRouter client tests.

All tests use httpx.MockTransport. No real network. No paid API requests.
Each test sets its own AI settings via the `configure_settings` fixture.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
import httpx

from backend.app.ai.exceptions import (
    OpenRouterAuthError,
    OpenRouterConfigError,
    OpenRouterConnectionError,
    OpenRouterDisabledError,
    OpenRouterRateLimitError,
    OpenRouterResponseError,
    OpenRouterServerError,
    OpenRouterTimeoutError,
)
from backend.app.ai.openrouter import OpenRouterClient


AI_ENV_VARS = (
    "AI_ENABLED", "AI_PROVIDER", "AI_MODEL", "AI_API_KEY", "AI_BASE_URL",
    "AI_TIMEOUT_SECONDS", "AI_MAX_TOKENS", "AI_TEMPERATURE",
    "OPENROUTER_API_KEY", "OPENROUTER_MODEL",
)


@pytest.fixture
def configure_settings(monkeypatch):
    """Factory to set AI settings for a single test and inject them
    into the openrouter module's `settings` reference."""
    def _set(**env):
        for var in AI_ENV_VARS:
            monkeypatch.delenv(var, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        from backend.app.config.settings import Settings
        import backend.app.ai.openrouter as or_mod
        new_settings = Settings(_env_file=None)
        monkeypatch.setattr(or_mod, "settings", new_settings)
        return new_settings
    return _set


def _mock_client(handler):
    transport = httpx.MockTransport(handler)
    return httpx.AsyncClient(transport=transport)


def _ok_handler(payload=None):
    async def handler(request):
        return httpx.Response(200, json=payload or {"choices": [{"message": {"content": "hi"}}]})
    return handler


# ===========================================================================
# Disabled / misconfigured
# ===========================================================================

class TestDisabled:
    @pytest.mark.asyncio
    async def test_disabled_raises(self, configure_settings):
        configure_settings(AI_ENABLED="false")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterDisabledError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_disabled_does_not_call_handler(self, configure_settings):
        configure_settings(AI_ENABLED="false")
        called = {"n": 0}
        async def handler(request):
            called["n"] += 1
            return httpx.Response(200, json={})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterDisabledError):
                await client.chat_completion([{"role": "user", "content": "x"}])
        assert called["n"] == 0

    @pytest.mark.asyncio
    async def test_enabled_missing_key_raises(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_MODEL="m")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterConfigError, match="API key"):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_enabled_missing_model_raises(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterConfigError, match="model"):
                await client.chat_completion([{"role": "user", "content": "x"}])


# ===========================================================================
# Request construction
# ===========================================================================

class TestRequestConstruction:
    @pytest.mark.asyncio
    async def test_url_is_base_url_plus_path(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m",
                           AI_BASE_URL="https://example.test/api/v1")
        captured = {}
        async def handler(request):
            captured["url"] = str(request.url)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}])
        assert captured["url"] == "https://example.test/api/v1/chat/completions"

    @pytest.mark.asyncio
    async def test_auth_header_contains_bearer_key(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="secret-key-xyz", AI_MODEL="m")
        captured = {}
        async def handler(request):
            captured["auth"] = request.headers.get("authorization")
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}])
        assert captured["auth"] == "Bearer secret-key-xyz"

    @pytest.mark.asyncio
    async def test_content_type_header(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        captured = {}
        async def handler(request):
            captured["ct"] = request.headers.get("content-type")
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}])
        assert captured["ct"] == "application/json"

    @pytest.mark.asyncio
    async def test_body_contains_settings_defaults(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="default-model",
                           AI_MAX_TOKENS="500", AI_TEMPERATURE="0.3")
        import json as _json
        captured = {}
        async def handler(request):
            captured["body"] = _json.loads(request.content)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "hello"}])
        b = captured["body"]
        assert b["model"] == "default-model"
        assert b["messages"] == [{"role": "user", "content": "hello"}]
        assert b["max_tokens"] == 500
        assert b["temperature"] == 0.3

    @pytest.mark.asyncio
    async def test_model_override(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="default-model")
        import json as _json
        captured = {}
        async def handler(request):
            captured["body"] = _json.loads(request.content)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}], model="override")
        assert captured["body"]["model"] == "override"

    @pytest.mark.asyncio
    async def test_max_tokens_override(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m", AI_MAX_TOKENS="500")
        import json as _json
        captured = {}
        async def handler(request):
            captured["body"] = _json.loads(request.content)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}], max_tokens=42)
        assert captured["body"]["max_tokens"] == 42

    @pytest.mark.asyncio
    async def test_temperature_override(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m", AI_TEMPERATURE="0.3")
        import json as _json
        captured = {}
        async def handler(request):
            captured["body"] = _json.loads(request.content)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}], temperature=1.5)
        assert captured["body"]["temperature"] == 1.5

    @pytest.mark.asyncio
    async def test_messages_passthrough(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        import json as _json
        msgs = [
            {"role": "system", "content": "be nice"},
            {"role": "user", "content": "hello"},
        ]
        captured = {}
        async def handler(request):
            captured["body"] = _json.loads(request.content)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion(msgs)
        assert captured["body"]["messages"] == msgs


# ===========================================================================
# Successful response
# ===========================================================================

class TestSuccessfulResponse:
    @pytest.mark.asyncio
    async def test_returns_parsed_dict(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        payload = {"choices": [{"message": {"content": "hi"}}], "usage": {"total_tokens": 5}}
        async with _mock_client(_ok_handler(payload)) as mock:
            client = OpenRouterClient(http_client=mock)
            result = await client.chat_completion([{"role": "user", "content": "x"}])
        assert result == payload

    @pytest.mark.asyncio
    async def test_multiple_choices_accepted(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        payload = {"choices": [{"message": {"content": "a"}}, {"message": {"content": "b"}}]}
        async with _mock_client(_ok_handler(payload)) as mock:
            client = OpenRouterClient(http_client=mock)
            result = await client.chat_completion([{"role": "user", "content": "x"}])
        assert len(result["choices"]) == 2

    @pytest.mark.asyncio
    async def test_extra_fields_preserved(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        payload = {"choices": [{"message": {"content": "hi"}}],
                   "id": "test-id", "model": "test-model"}
        async with _mock_client(_ok_handler(payload)) as mock:
            client = OpenRouterClient(http_client=mock)
            result = await client.chat_completion([{"role": "user", "content": "x"}])
        assert result["id"] == "test-id"
        assert result["model"] == "test-model"

    @pytest.mark.asyncio
    async def test_empty_messages_rejected(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterConfigError, match="messages"):
                await client.chat_completion([])


# ===========================================================================
# Auth errors
# ===========================================================================

class TestAuthErrors:
    @pytest.mark.asyncio
    async def test_401_raises_auth_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(401, json={"error": "invalid key"})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterAuthError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_403_raises_auth_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(403, json={})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterAuthError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_auth_error_does_not_leak_key(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="super-secret-key-123", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(401, json={})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            try:
                await client.chat_completion([{"role": "user", "content": "x"}])
            except OpenRouterAuthError as e:
                assert "super-secret-key-123" not in str(e)
                assert "super-secret-key-123" not in repr(e)


# ===========================================================================
# Rate limit
# ===========================================================================

class TestRateLimit:
    @pytest.mark.asyncio
    async def test_429_raises_rate_limit_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(429, json={})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterRateLimitError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_rate_limit_message_mentions_429(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(429, json={})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            try:
                await client.chat_completion([{"role": "user", "content": "x"}])
            except OpenRouterRateLimitError as e:
                assert "429" in str(e)


# ===========================================================================
# Server errors
# ===========================================================================

class TestServerErrors:
    @pytest.mark.asyncio
    async def test_500_raises_server_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(500, text="oops")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterServerError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_502_raises_server_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(502, text="bad gateway")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterServerError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_503_raises_server_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(503, text="unavailable")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterServerError):
                await client.chat_completion([{"role": "user", "content": "x"}])


# ===========================================================================
# Connection / timeout
# ===========================================================================

class TestConnectionErrors:
    @pytest.mark.asyncio
    async def test_connect_error_raises_connection_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            raise httpx.ConnectError("simulated")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterConnectionError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_timeout_raises_timeout_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            raise httpx.ReadTimeout("simulated timeout")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterTimeoutError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_generic_http_error_raises_connection_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            raise httpx.RemoteProtocolError("simulated protocol error")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterConnectionError):
                await client.chat_completion([{"role": "user", "content": "x"}])


# ===========================================================================
# Malformed response
# ===========================================================================

class TestMalformedResponse:
    @pytest.mark.asyncio
    async def test_non_json_body_raises_response_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(200, text="not json at all")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterResponseError, match="non-JSON"):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_json_list_raises_response_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(200, json=[1, 2, 3])
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterResponseError, match="not a JSON object"):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_missing_choices_raises_response_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(200, json={"other": "stuff"})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterResponseError, match="choices"):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_empty_choices_raises_response_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(200, json={"choices": []})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterResponseError):
                await client.chat_completion([{"role": "user", "content": "x"}])

    @pytest.mark.asyncio
    async def test_choices_not_list_raises_response_error(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(200, json={"choices": "not a list"})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterResponseError):
                await client.chat_completion([{"role": "user", "content": "x"}])


# ===========================================================================
# Secret leakage prevention
# ===========================================================================

class TestSecretLeakage:
    @pytest.mark.asyncio
    async def test_repr_does_not_contain_key(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="my-super-secret-key", AI_MODEL="m")
        client = OpenRouterClient()
        assert "my-super-secret-key" not in repr(client)

    @pytest.mark.asyncio
    async def test_str_of_client_does_not_contain_key(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="my-super-secret-key", AI_MODEL="m")
        client = OpenRouterClient()
        assert "my-super-secret-key" not in str(client)

    @pytest.mark.asyncio
    async def test_auth_error_str_no_key(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="leaky-test-key-789", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(401, json={})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterAuthError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "x"}])
        assert "leaky-test-key-789" not in str(exc_info.value)
        assert "leaky-test-key-789" not in repr(exc_info.value)

    @pytest.mark.asyncio
    async def test_response_error_no_key(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="leaky-test-key-789", AI_MODEL="m")
        async def handler(request):
            return httpx.Response(200, text="bad")
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            with pytest.raises(OpenRouterResponseError) as exc_info:
                await client.chat_completion([{"role": "user", "content": "x"}])
        assert "leaky-test-key-789" not in str(exc_info.value)


# ===========================================================================
# Client lifecycle
# ===========================================================================

class TestClientLifecycle:
    @pytest.mark.asyncio
    async def test_context_manager_opens_and_closes(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        client = OpenRouterClient()
        assert client._client is None
        async with client:
            assert client._client is not None
        assert client._client is None

    @pytest.mark.asyncio
    async def test_injected_client_not_closed(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            assert client._owns_client is False
        # After the outer `async with mock` exits, mock is closed. But
        # while inside, our client should not have closed it.
        async with _mock_client(_ok_handler()) as mock2:
            client2 = OpenRouterClient(http_client=mock2)
            await client2.chat_completion([{"role": "user", "content": "x"}])
            # mock2 still usable
            assert not mock2.is_closed

    @pytest.mark.asyncio
    async def test_uninitialized_client_raises(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m")
        client = OpenRouterClient()  # no context, no injection
        with pytest.raises(OpenRouterConfigError, match="not initialized"):
            await client.chat_completion([{"role": "user", "content": "x"}])


# ===========================================================================
# Timeout override
# ===========================================================================

class TestTimeoutOverride:
    @pytest.mark.asyncio
    async def test_timeout_override_accepted(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m",
                           AI_TIMEOUT_SECONDS="30")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            result = await client.chat_completion(
                [{"role": "user", "content": "x"}], timeout=5.0
            )
        assert "choices" in result

    @pytest.mark.asyncio
    async def test_default_timeout_from_settings(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m",
                           AI_TIMEOUT_SECONDS="60")
        async with _mock_client(_ok_handler()) as mock:
            client = OpenRouterClient(http_client=mock)
            result = await client.chat_completion([{"role": "user", "content": "x"}])
        assert "choices" in result


# ===========================================================================
# Base URL handling
# ===========================================================================

class TestBaseUrlHandling:
    @pytest.mark.asyncio
    async def test_base_url_with_trailing_slash(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m",
                           AI_BASE_URL="https://example.test/v1/")
        captured = {}
        async def handler(request):
            captured["url"] = str(request.url)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}])
        assert captured["url"] == "https://example.test/v1/chat/completions"

    @pytest.mark.asyncio
    async def test_base_url_without_trailing_slash(self, configure_settings):
        configure_settings(AI_ENABLED="true", AI_API_KEY="k", AI_MODEL="m",
                           AI_BASE_URL="https://example.test/v1")
        captured = {}
        async def handler(request):
            captured["url"] = str(request.url)
            return httpx.Response(200, json={"choices": [{}]})
        async with _mock_client(handler) as mock:
            client = OpenRouterClient(http_client=mock)
            await client.chat_completion([{"role": "user", "content": "x"}])
        assert captured["url"] == "https://example.test/v1/chat/completions"
