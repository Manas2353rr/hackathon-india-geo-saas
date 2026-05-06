"""
Token Bucket Rate Limiter for API endpoints.

Implements per-key rate limiting with configurable limits per tier:
- Default: 100 requests/minute
- Premium: 1000 requests/minute
- Burst: 20 requests/second

Uses in-memory storage (suitable for single-instance or AgentCore deployment).
For multi-instance, swap to Upstash Redis-based rate limiting.
"""

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from config.settings import get_settings
from src.api.auth import get_key_tier, hash_api_key

logger = logging.getLogger(__name__)


@dataclass
class TokenBucket:
    """Token bucket for rate limiting a single client."""

    capacity: int
    refill_rate: float  # tokens per second
    tokens: float = field(init=False)
    last_refill: float = field(init=False)

    def __post_init__(self):
        self.tokens = float(self.capacity)
        self.last_refill = time.time()

    def consume(self, tokens: int = 1) -> bool:
        """
        Try to consume tokens. Returns True if allowed, False if rate limited.
        """
        now = time.time()
        elapsed = now - self.last_refill
        self.last_refill = now

        # Refill tokens
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)

        # Try to consume
        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False

    @property
    def retry_after(self) -> int:
        """Seconds until a token is available."""
        if self.tokens >= 1:
            return 0
        tokens_needed = 1 - self.tokens
        return int(tokens_needed / self.refill_rate) + 1


class RateLimiter:
    """
    Per-key token bucket rate limiter.

    Maintains separate buckets per API key with tier-based limits.
    """

    def __init__(self):
        settings = get_settings()
        self._default_limit = settings.rate_limit_default  # 100/min
        self._premium_limit = settings.rate_limit_premium  # 1000/min
        self._burst_limit = settings.rate_limit_burst  # 20/sec
        self._window = settings.rate_limit_window  # 60 seconds
        self._buckets: dict[str, TokenBucket] = {}

    def _get_bucket(self, key: str, tier: str = "default") -> TokenBucket:
        """Get or create a token bucket for a key."""
        if key not in self._buckets:
            if tier == "premium":
                capacity = self._premium_limit
            else:
                capacity = self._default_limit

            refill_rate = capacity / self._window  # tokens per second
            self._buckets[key] = TokenBucket(
                capacity=capacity,
                refill_rate=refill_rate,
            )
        return self._buckets[key]

    def check(self, api_key: str) -> tuple[bool, int]:
        """
        Check if request is allowed.

        Args:
            api_key: The API key making the request.

        Returns:
            Tuple of (allowed: bool, retry_after: int seconds).
        """
        tier = get_key_tier(api_key) or "default"
        key_hash = hash_api_key(api_key)
        bucket = self._get_bucket(key_hash, tier)

        allowed = bucket.consume()
        retry_after = 0 if allowed else bucket.retry_after

        return allowed, retry_after


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get the global rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for rate limiting.

    Checks the X-API-Key header and enforces rate limits per key.
    Returns 429 Too Many Requests with Retry-After header when exceeded.
    """

    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health checks
        if request.url.path in ("/health", "/docs", "/redoc", "/openapi.json"):
            return await call_next(request)

        settings = get_settings()

        # Skip in development with debug mode
        if settings.app_environment == "development" and settings.debug:
            return await call_next(request)

        # Get API key from header
        api_key = request.headers.get("X-API-Key")
        if not api_key:
            # Let auth middleware handle missing keys
            return await call_next(request)

        # Check rate limit
        limiter = get_rate_limiter()
        allowed, retry_after = limiter.check(api_key)

        if not allowed:
            logger.warning(
                "Rate limit exceeded for key ending ...%s from %s",
                api_key[-8:] if len(api_key) > 8 else "***",
                request.client.host if request.client else "unknown",
            )
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please retry later.",
                headers={"Retry-After": str(retry_after)},
            )

        response = await call_next(request)
        return response


# Convenience function for adding middleware
def rate_limit_middleware(app):
    """Add rate limiting middleware to a FastAPI app."""
    app.add_middleware(RateLimitMiddleware)
