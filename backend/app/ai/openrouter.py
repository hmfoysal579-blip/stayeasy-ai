"""OpenRouter provider client (Step 4.2 + Phase 7.2 tool support).

Reads configuration from `backend.app.config.settings`. Does NOT implement
chat endpoints, conversation storage, prompts, or context.

Phase 7.2: adds optional `tools` and `tool_choice` parameters forwarded to
the provider body, enabling native tool-calling. When neither is passed,
behavior is byte-identical to Phase 4.2.

Security:
- The API key is read from SecretStr and placed only in the
  Authorization header. It never appears in exceptions, logs, or
  repr output.
- No raw response body or Authorization header is ever included in
  any error message.
"""
from __future__ import annotations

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
from backend.app.config.settings import settings


class OpenRouterClient:
    """Async client for OpenRouter's chat-completions API."""

    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        self._client = http_client
        self._owns_client = http_client is None

    async def __aenter__(self) -> "OpenRouterClient":
        if self._client is None:
            self._client = httpx.AsyncClient()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
        self._client = None

    def _check_ready(self) -> None:
        if not settings.ai_enabled:
            raise OpenRouterDisabledError(
                "AI is disabled in configuration (set AI_ENABLED=true to enable)"
            )
        if not settings.ai_api_key.get_secret_value():
            raise OpenRouterConfigError(
                "AI API key is not configured (set AI_API_KEY in .env)"
            )
        if not settings.ai_model:
            raise OpenRouterConfigError(
                "AI model is not configured (set AI_MODEL in .env)"
            )

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        timeout: float | None = None,
        tools: list[dict] | None = None,
        tool_choice: str | dict | None = None,
    ) -> dict:
        """Send a chat completion request to OpenRouter.

        Phase 7.2 additions:
            tools: OpenAI-compatible tools=[...] payload (optional).
            tool_choice: "auto" / "none" / {"type":"function",...} (optional).
        """
        self._check_ready()
        if not messages:
            raise OpenRouterConfigError("messages must be a non-empty list")

        if self._client is None:
            raise OpenRouterConfigError(
                "OpenRouterClient is not initialized; use "
                "'async with OpenRouterClient() as client:' or inject "
                "an httpx.AsyncClient."
            )

        url = f"{settings.ai_base_url.rstrip('/')}/chat/completions"
        api_key = settings.ai_api_key.get_secret_value()

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://stayeasy.ai",
            "X-Title": "StayEasy.ai",
        }

        body = {
            "model": model if model is not None else settings.ai_model,
            "messages": messages,
            "max_tokens": (
                max_tokens if max_tokens is not None else settings.ai_max_tokens
            ),
            "temperature": (
                temperature
                if temperature is not None
                else settings.ai_temperature
            ),
        }
        if tools:
            body["tools"] = tools
        if tool_choice is not None:
            body["tool_choice"] = tool_choice

        request_timeout = (
            timeout
            if timeout is not None
            else float(settings.ai_timeout_seconds)
        )

        try:
            response = await self._client.post(
                url, headers=headers, json=body, timeout=request_timeout
            )
        except httpx.TimeoutException:
            raise OpenRouterTimeoutError(
                "OpenRouter request timed out"
            ) from None
        except httpx.ConnectError:
            raise OpenRouterConnectionError(
                "Failed to connect to OpenRouter"
            ) from None
        except httpx.HTTPError:
            raise OpenRouterConnectionError(
                "HTTP transport error while contacting OpenRouter"
            ) from None

        status = response.status_code

        if status in (401, 403):
            raise OpenRouterAuthError(
                f"OpenRouter authentication failed (HTTP {status})"
            )
        if status == 429:
            raise OpenRouterRateLimitError(
                "OpenRouter rate limit exceeded (HTTP 429)"
            )
        if 500 <= status < 600:
            raise OpenRouterServerError(
                f"OpenRouter server error (HTTP {status})"
            )
        if status >= 400:
            raise OpenRouterResponseError(
                f"OpenRouter returned unexpected HTTP {status}"
            )

        try:
            data = response.json()
        except Exception:
            raise OpenRouterResponseError(
                "OpenRouter returned a non-JSON response"
            ) from None

        if not isinstance(data, dict):
            raise OpenRouterResponseError(
                "OpenRouter response is not a JSON object"
            )

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise OpenRouterResponseError(
                "OpenRouter response has missing or empty 'choices'"
            )

        return data

    def __repr__(self) -> str:
        return (
            f"OpenRouterClient(base_url={settings.ai_base_url!r}, "
            f"model={settings.ai_model!r}, owns_client={self._owns_client})"
        )
