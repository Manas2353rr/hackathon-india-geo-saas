"""
FastAPI middleware for authentication, rate limiting, and error handling.

Middleware stack (applied in reverse order of registration):
1. ErrorHandlingMiddleware - catches exceptions, returns standardized errors
2. RateLimitMiddleware - enforces token bucket rate limits
3. AuthMiddleware - validates API keys

Public paths (no auth required):
- /health
- /docs, /redoc, /openapi.json
"""

import asyncio
import logging
import time
import uuid
from typing import Callable, Optional

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from config.settings import get_settings
from src.api.auth import (
    API_KEY_HEADER,
    APIKeyInfo,
    APIKeyTier,
    get_rate_limit_for_tier,
    validate_api_key,
)
from src.api.rate_limiter import TokenBucketRateLimiter

logger = logging.getLogger(__name__)

# Paths that don't require authentication
PUBLIC_PATHS = {
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/",
}


def _is_public_path(path: str) -> bool:
    """Check if a request path is public (no auth required)."""
    return path in PUBLIC_PATHS or path.startswith("/docs") or path.startswith("/redoc")


# ---------------------------------------------------------------------------
# Authentication Middleware
# ---------------------------------------------------------------------------


class AuthMiddleware(BaseHTTPMiddleware):
    """
    API Key authentication middleware.

    Validates the X-API-Key header on all non-public endpoints.
    Returns HTTP 401 for missing or invalid keys.
    Attaches key info to request state for downstream use.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Process request through authentication check."""
        # Skip auth for public paths
        if _is_public_path(request.url.path):
            return await call_next(request)

        # Extract API key from header
        api_key = request.headers.get(API_KEY_HEADER)

        # Validate key
        key_info = validate_api_key(api_key)

        if key_info is None:
            logger.warning(
                "Authentication failed: invalid or missing API key for %s %s",
                request.method,
                request.url.path,
            )
            return JSONResponse(
                status_code=401,
                content={
                    "error": "UNAUTHORIZED",
                    "message": "Invalid or missing API key",
                    "detail": f"Provide a valid API key in the '{API_KEY_HEADER}' header.",
                    "status_code": 401,
                },
            )

        # Attach key info to request state for rate limiter
        request.state.api_key_info = key_info

        return await call_next(request)


# ---------------------------------------------------------------------------
# Rate Limiting Middleware
# ---------------------------------------------------------------------------


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Token bucket rate limiting middleware.

    Enforces per-key rate limits using Upstash Redis (or in-memory fallback).
    Returns HTTP 429 with Retry-After header when limit exceeded.

    Rate limits:
    - Default tier: 100 requests/minute
    - Premium tier: 1000 requests/minute
    - Burst: 20 requests in 1 second
    """

    def __init__(self, app: ASGIApp):
        """Initialize with rate limiter instance."""
        super().__init__(app)
        self._limiter = TokenBucketRateLimiter()

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Process request through rate limit check."""
        # Skip rate limiting for public paths
        if _is_public_path(request.url.path):
            return await call_next(request)

        # Get key info from auth middleware (set in request.state)
        key_info: Optional[APIKeyInfo] = getattr(request.state, "api_key_info", None)

        if key_info is None:
            # No key info means auth middleware already rejected or path is public
            return await call_next(request)

        # Determine rate limit for this key's tier
        limit = get_rate_limit_for_tier(key_info.tier)

        # Check rate limit
        result = self._limiter.check(key_info.key_id, limit)

        if not result.allowed:
            retry_after = result.retry_after or 1
            logger.info(
                "Rate limit exceeded for key %s (tier: %s, limit: %d/min)",
                key_info.key_id[:8],
                key_info.tier.value,
                limit,
            )
            return JSONResponse(
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(result.limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(result.reset_at)),
                },
                content={
                    "error": "RATE_LIMIT_EXCEEDED",
                    "message": "Rate limit exceeded. Please retry after the specified time.",
                    "detail": f"Limit: {limit} requests per minute. Retry after {retry_after} seconds.",
                    "status_code": 429,
                    "retry_after": retry_after,
                },
            )

        # Add rate limit headers to response
        response = await call_next(request)

        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)
        response.headers["X-RateLimit-Reset"] = str(int(result.reset_at))

        return response


# ---------------------------------------------------------------------------
# Error Handling Middleware
# ---------------------------------------------------------------------------


class DatabaseUnavailableError(Exception):
    """Raised when the database is temporarily unavailable after retries."""

    pass


class AgentTimeoutError(Exception):
    """Raised when an agent invocation exceeds the timeout."""

    pass


class LowConfidenceWarning(Exception):
    """Raised when an agent response has low confidence (< 0.5)."""

    def __init__(self, message: str, confidence: float, partial_result: Optional[dict] = None):
        super().__init__(message)
        self.confidence = confidence
        self.partial_result = partial_result


async def with_database_retry(func: Callable, *args, max_retries: int = 3, **kwargs):
    """
    Execute a database operation with exponential backoff retry.

    Args:
        func: The async or sync function to execute.
        max_retries: Maximum number of retry attempts (default: 3).
        *args, **kwargs: Arguments passed to the function.

    Returns:
        The function result.

    Raises:
        DatabaseUnavailableError: If all retries are exhausted.
    """
    last_error = None

    for attempt in range(max_retries):
        try:
            if asyncio.iscoroutinefunction(func):
                return await func(*args, **kwargs)
            else:
                return func(*args, **kwargs)
        except (ConnectionError, OSError, TimeoutError) as e:
            last_error = e
            if attempt < max_retries - 1:
                # Exponential backoff: 1s, 2s, 4s
                wait_time = 2**attempt
                logger.warning(
                    "Database operation failed (attempt %d/%d): %s. "
                    "Retrying in %ds...",
                    attempt + 1,
                    max_retries,
                    str(e),
                    wait_time,
                )
                await asyncio.sleep(wait_time)
            else:
                logger.error(
                    "Database operation failed after %d attempts: %s",
                    max_retries,
                    str(e),
                )

    raise DatabaseUnavailableError(
        f"Database temporarily unavailable after {max_retries} attempts: {last_error}"
    )


async def with_agent_timeout(func: Callable, *args, timeout: int = 30, **kwargs):
    """
    Execute an agent operation with timeout.

    Args:
        func: The async or sync function to execute.
        timeout: Timeout in seconds (default: 30).
        *args, **kwargs: Arguments passed to the function.

    Returns:
        The function result.

    Raises:
        AgentTimeoutError: If the operation exceeds the timeout.
    """
    try:
        if asyncio.iscoroutinefunction(func):
            return await asyncio.wait_for(func(*args, **kwargs), timeout=timeout)
        else:
            # Run sync function in executor with timeout
            loop = asyncio.get_event_loop()
            return await asyncio.wait_for(
                loop.run_in_executor(None, lambda: func(*args, **kwargs)),
                timeout=timeout,
            )
    except asyncio.TimeoutError:
        raise AgentTimeoutError(
            f"Agent processing timeout after {timeout} seconds"
        )


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """
    Centralized error handling middleware.

    Catches exceptions and maps them to standardized HTTP error responses:
    - DatabaseUnavailableError → HTTP 503
    - AgentTimeoutError → HTTP 504
    - LowConfidenceWarning → HTTP 200 with warning flag
    - ValueError → HTTP 400
    - Exception → HTTP 500

    All error responses follow the ErrorResponse schema.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Process request with error handling."""
        request_id = str(uuid.uuid4())
        start_time = time.time()

        try:
            response = await call_next(request)

            # Log slow requests
            elapsed = time.time() - start_time
            if elapsed > 5.0:
                logger.warning(
                    "Slow request: %s %s took %.2fs (request_id: %s)",
                    request.method,
                    request.url.path,
                    elapsed,
                    request_id,
                )

            return response

        except DatabaseUnavailableError as e:
            logger.error("Database unavailable: %s (request_id: %s)", e, request_id)
            return JSONResponse(
                status_code=503,
                headers={"Retry-After": "30"},
                content={
                    "error": "DATABASE_UNAVAILABLE",
                    "message": "Database temporarily unavailable",
                    "detail": "The database is experiencing connectivity issues. Please retry.",
                    "status_code": 503,
                    "trace_id": request_id,
                },
            )

        except AgentTimeoutError as e:
            logger.error("Agent timeout: %s (request_id: %s)", e, request_id)
            return JSONResponse(
                status_code=504,
                content={
                    "error": "AGENT_TIMEOUT",
                    "message": "Agent processing timeout",
                    "detail": str(e),
                    "status_code": 504,
                    "trace_id": request_id,
                },
            )

        except LowConfidenceWarning as e:
            logger.warning(
                "Low confidence response: %.2f (request_id: %s)",
                e.confidence,
                request_id,
            )
            return JSONResponse(
                status_code=200,
                content={
                    "warning": "LOW_CONFIDENCE",
                    "message": str(e),
                    "confidence": e.confidence,
                    "result": e.partial_result,
                    "requires_verification": True,
                    "trace_id": request_id,
                },
            )

        except ValueError as e:
            return JSONResponse(
                status_code=400,
                content={
                    "error": "VALIDATION_ERROR",
                    "message": str(e),
                    "status_code": 400,
                    "trace_id": request_id,
                },
            )

        except Exception as e:
            logger.error(
                "Unhandled error in %s %s: %s (request_id: %s)",
                request.method,
                request.url.path,
                str(e),
                request_id,
                exc_info=True,
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": "INTERNAL_ERROR",
                    "message": "An internal error occurred. Please try again.",
                    "status_code": 500,
                    "trace_id": request_id,
                },
            )
