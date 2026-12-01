"""Phase 10.4 — In-memory rate limiter.

Design notes:
  - Sliding-window counter using a deque of request timestamps.
  - O(1) per check after bucket pruning.
  - Single-process, in-memory only. Does NOT survive process restart.
  - Does NOT work across multiple uvicorn workers or processes.
    For production scale-out, migrate to Redis-backed storage.
  - Sufficient for a single-process local deployment and reasonable
    defense-in-depth against accidental abuse.

Rate limits applied (see api/auth.py and api/chat.py):
  - Login:   5 attempts per 15 minutes per username
  - Chat:    20 messages per 60 seconds per authenticated user_id

The `reset()` method exists for use by tests and for resetting the
login counter after a successful login (so a user who mistypes once
and then succeeds is not penalized).
"""
from collections import defaultdict, deque
from time import time
from typing import Optional


class RateLimiter:
    """Sliding-window in-memory rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque] = defaultdict(deque)

    def is_allowed(
        self, key: str, max_requests: int, window_seconds: int
    ) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds).

        If allowed: retry_after is 0.
        If blocked: retry_after is seconds until the oldest request drops.
        """
        now = time()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            retry_after = int(bucket[0] + window_seconds - now) + 1
            return False, max(1, retry_after)
        bucket.append(now)
        return True, 0

    def reset(self, key: Optional[str] = None) -> None:
        """Clear a specific bucket, or all buckets if key is None."""
        if key is None:
            self._buckets.clear()
        else:
            self._buckets.pop(key, None)


# Module-level singletons
login_limiter = RateLimiter()
chat_limiter = RateLimiter()
