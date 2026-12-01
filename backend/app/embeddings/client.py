"""OpenAI embeddings HTTP client (Phase 6.3).

Uses existing httpx dependency. Does NOT install the openai SDK.
Separate auth from OpenRouter chat auth (settings.embedding_api_key).
"""
import httpx

from backend.app.config.settings import settings


EMBEDDING_ENDPOINT = "https://api.openai.com/v1/embeddings"


class EmbeddingError(Exception):
    """Base error for embedding operations."""


class EmbeddingConfigError(EmbeddingError):
    """API key missing or invalid config."""


class EmbeddingAuthError(EmbeddingError):
    """Provider rejected credentials (401/403)."""


class EmbeddingRateLimitError(EmbeddingError):
    """Provider rate limited (429)."""


class EmbeddingServerError(EmbeddingError):
    """Provider 5xx."""


class EmbeddingTimeoutError(EmbeddingError):
    """Provider did not respond in time."""


class EmbeddingConnectionError(EmbeddingError):
    """Transport error reaching provider."""


class EmbeddingResponseError(EmbeddingError):
    """Provider returned malformed or unexpected response."""


async def embed_batch(
    texts: list[str],
    *,
    model: str | None = None,
    dimensions: int | None = None,
    timeout: float | None = None,
    _client: httpx.AsyncClient | None = None,
) -> list[list[float]]:
    """Embed a list of texts in one API call. Returns list of vectors in order.

    Client is responsible for batching. Provider hard limit is 2048 inputs
    per request; callers must not exceed that.

    Raises typed EmbeddingError subclasses on failure. Never includes
    the API key or document content in error messages.
    """
    api_key = settings.embedding_api_key.get_secret_value()
    if not api_key:
        raise EmbeddingConfigError("Embedding API key not configured")

    model = model or settings.embedding_model
    dimensions = dimensions or settings.embedding_dimensions
    timeout = timeout if timeout is not None else float(settings.embedding_timeout_seconds)

    if not texts:
        return []
    if len(texts) > 2048:
        raise EmbeddingConfigError("Batch exceeds 2048 inputs")

    payload = {
        "input": texts,
        "model": model,
        "dimensions": dimensions,
        "encoding_format": "float",
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        if _client is None:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    EMBEDDING_ENDPOINT, headers=headers, json=payload, timeout=timeout
                )
        else:
            response = await _client.post(
                EMBEDDING_ENDPOINT, headers=headers, json=payload, timeout=timeout
            )
    except httpx.TimeoutException:
        raise EmbeddingTimeoutError("Embedding provider timed out") from None
    except httpx.ConnectError:
        raise EmbeddingConnectionError("Cannot reach embedding provider") from None
    except httpx.HTTPError:
        raise EmbeddingConnectionError("Transport error reaching embedding provider") from None

    status = response.status_code
    if status in (401, 403):
        raise EmbeddingAuthError(f"Authentication failed (HTTP {status})")
    if status == 429:
        raise EmbeddingRateLimitError("Rate limit exceeded (HTTP 429)")
    if 500 <= status < 600:
        raise EmbeddingServerError(f"Provider server error (HTTP {status})")
    if status != 200:
        raise EmbeddingResponseError(f"Unexpected HTTP {status}")

    try:
        data = response.json()
    except Exception:
        raise EmbeddingResponseError("Non-JSON response from provider") from None

    if not isinstance(data, dict):
        raise EmbeddingResponseError("Response is not a JSON object")
    items = data.get("data")
    if not isinstance(items, list) or len(items) != len(texts):
        raise EmbeddingResponseError("Vector count does not match input count")

    vectors: list[list[float]] = []
    for item in items:
        if not isinstance(item, dict):
            raise EmbeddingResponseError("Malformed item")
        vec = item.get("embedding")
        if not isinstance(vec, list) or len(vec) != dimensions:
            raise EmbeddingResponseError(f"Vector not {dimensions} dimensions")
        for v in vec:
            if not isinstance(v, (int, float)):
                raise EmbeddingResponseError("Non-numeric vector value")
            # Reject NaN/Inf
            if v != v or v in (float("inf"), float("-inf")):
                raise EmbeddingResponseError("Non-finite vector value")
        vectors.append(vec)

    return vectors
