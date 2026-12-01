"""OpenRouter error hierarchy (Step 4.2).

All exceptions inherit from OpenRouterError. None of them ever contain
the API key, Authorization header, or raw request/response bodies in
their message or attributes.
"""
from __future__ import annotations


class OpenRouterError(Exception):
    """Base exception for all OpenRouter provider errors.

    Never includes secrets. Safe to convert to a user-facing error.
    """

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class OpenRouterDisabledError(OpenRouterError):
    """AI is disabled in configuration (`AI_ENABLED=false`)."""


class OpenRouterConfigError(OpenRouterError):
    """AI is enabled but configuration is invalid or incomplete
    (missing API key, missing model, empty messages)."""


class OpenRouterAuthError(OpenRouterError):
    """Provider rejected credentials (HTTP 401 or 403)."""


class OpenRouterRateLimitError(OpenRouterError):
    """Provider returned HTTP 429 (rate limit)."""


class OpenRouterServerError(OpenRouterError):
    """Provider returned HTTP 5xx."""


class OpenRouterConnectionError(OpenRouterError):
    """Network-level connection failure (DNS, refused, reset)."""


class OpenRouterTimeoutError(OpenRouterError):
    """Request exceeded the configured timeout."""


class OpenRouterResponseError(OpenRouterError):
    """Provider returned a malformed or unexpected response body."""

