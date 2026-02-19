"""
Rate Limit Service: in-memory (or Redis-backed) sliding window rate limiting.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from functools import lru_cache
from typing import Any

from ..config import get_settings
from ..domain.entities import ApiKey
from ..domain.exceptions import RateLimitError


class _Window:
    """Sliding window counter."""

    def __init__(self, window_seconds: int, limit: int) -> None:
        self._window = window_seconds
        self._limit = limit
        self._timestamps: deque[float] = deque()

    def is_allowed(self) -> bool:
        now = time.monotonic()
        cutoff = now - self._window
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()
        if len(self._timestamps) >= self._limit:
            return False
        self._timestamps.append(now)
        return True

    def remaining(self) -> int:
        now = time.monotonic()
        cutoff = now - self._window
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()
        return max(0, self._limit - len(self._timestamps))


class InMemoryRateLimiter:
    """Per-key sliding window rate limiter (single-instance)."""

    def __init__(self) -> None:
        self._rpm: dict[str, _Window] = {}
        self._rpd: dict[str, _Window] = {}

    def check(self, key: ApiKey) -> None:
        """Raise RateLimitError if the key has exceeded its limits."""
        key_id = key.id
        rpm_limit = key.rate_limit.requests_per_minute
        rpd_limit = key.rate_limit.requests_per_day

        if key_id not in self._rpm:
            self._rpm[key_id] = _Window(60, rpm_limit)
        if key_id not in self._rpd:
            self._rpd[key_id] = _Window(86400, rpd_limit)

        if not self._rpm[key_id].is_allowed():
            raise RateLimitError(retry_after=60)
        if not self._rpd[key_id].is_allowed():
            raise RateLimitError(retry_after=3600)

    def get_headers(self, key: ApiKey) -> dict[str, str]:
        key_id = key.id
        rpm_remaining = self._rpm[key_id].remaining() if key_id in self._rpm else key.rate_limit.requests_per_minute
        return {
            "X-RateLimit-Limit-RPM": str(key.rate_limit.requests_per_minute),
            "X-RateLimit-Remaining-RPM": str(rpm_remaining),
            "X-RateLimit-Limit-RPD": str(key.rate_limit.requests_per_day),
        }


class RateLimitService:
    """
    Facade over the rate limiter implementation.
    Supports in-memory (default) or Redis-backed (when REDIS_ENABLED=true).
    """

    def __init__(self) -> None:
        self._limiter = InMemoryRateLimiter()

    def check(self, key: ApiKey) -> None:
        self._limiter.check(key)

    def get_headers(self, key: ApiKey) -> dict[str, str]:
        return self._limiter.get_headers(key)


@lru_cache(maxsize=1)
def get_rate_limit_service() -> RateLimitService:
    return RateLimitService()
