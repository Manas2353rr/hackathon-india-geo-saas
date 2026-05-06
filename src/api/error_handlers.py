"""
Standardized error handling for the India Geo SaaS Platform API.

Provides consistent error responses across all endpoints with:
- Exponential backoff retry for database failures
- Agent timeout handling
- Hallucination detection flags
- Standardized error response format
"""

import logging
import time
from typing import Any, Callable, Optional

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, DBAPIError

from src.models.api import ErrorResponse

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Database Error Handling
# ---------------------------------------------------------------------------


class DatabaseUnavailableError(Exception):
    """Raised when database is unavailable after retries."""
    pass


class AgentTimeoutError(Exception):
    """Raised when an agent invocation exceeds timeout."""
    pass


class HallucinationWarning(Exception):
    """Raised when agent response may contain hallucinated data."""

    def __init__(self, message: str, confidence: float = 0.0):
        super().__init__(message)
        self.confidence = confidence


def execute_with_db_retry(
    func: Callable,
    max_retries: int = 3,
    *args,
    **kwargs,
) -> Any:
    """
    Execute a function with exponential backoff retry for DB failures.

    Args:
        func: Function to execute.
        max_retries: Maximum retry attempts (default: 3).

    Returns:
        Function result.

    Raises:
        DatabaseUnavailableError: After all retries exhausted.
    """
    backoff = 1
    last_error = None

    for attempt in range(max_retries):
        try:
            return func(*args, **kwargs)
        except (OperationalError, DBAPIError, ConnectionError) as e:
            last_error = e
            if attempt < max_retries - 1:
                logger.warning(
                    "Database operation failed (attempt %d/%d), retrying in %ds: %s",
                    attempt + 1,
                    max_retries,
                    backoff,
                    str(e),
                )
                time.sleep(backoff)
                backoff *= 2
            else:
                logger.error(
                    "Database operation failed after %d attempts: %s",
                    max_retries,
                    str(e),
                )

    raise DatabaseUnavailableError(
        f"Database temporarily unavailable after {max_retries} attempts: {last_error}"
    )


# ---------------------------------------------------------------------------
# Error Response Builders
# ---------------------------------------------------------------------------


def build_error_response(
    status_code: int,
    error: str,
    message: str,
    detail: Optional[str] = None,
    trace_id: Optional[str] = None,
) -> JSONResponse:
    """Build a standardized error JSON response."""
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(
            error=error,
            message=message,
            detail=detail,
            status_code=status_code,
            trace_id=trace_id,
        ).model_dump(mode="json"),
    )


def database_unavailable_response(trace_id: Optional[str] = None) -> JSONResponse:
    """503 - Database temporarily unavailable."""
    return build_error_response(
        status_code=503,
        error="DATABASE_UNAVAILABLE",
        message="Database temporarily unavailable. Please retry in a few seconds.",
        detail="NeonDB connection failed after 3 retry attempts with exponential backoff.",
        trace_id=trace_id,
    )


def agent_timeout_response(agent_name: str, trace_id: Optional[str] = None) -> JSONResponse:
    """504 - Agent processing timeout."""
    return build_error_response(
        status_code=504,
        error="AGENT_TIMEOUT",
        message=f"Agent processing timeout ({agent_name}). Try a simpler query.",
        detail=f"The {agent_name} exceeded the 30-second timeout limit.",
        trace_id=trace_id,
    )


def rate_limit_response(retry_after: int) -> JSONResponse:
    """429 - Rate limit exceeded."""
    return JSONResponse(
        status_code=429,
        content=ErrorResponse(
            error="RATE_LIMIT_EXCEEDED",
            message=f"Rate limit exceeded. Retry after {retry_after} seconds.",
            status_code=429,
        ).model_dump(mode="json"),
        headers={"Retry-After": str(retry_after)},
    )


def validation_error_response(detail: str, trace_id: Optional[str] = None) -> JSONResponse:
    """400 - Validation error."""
    return build_error_response(
        status_code=400,
        error="VALIDATION_ERROR",
        message="Invalid request parameters.",
        detail=detail,
        trace_id=trace_id,
    )


def hallucination_warning_response(
    data: dict,
    confidence: float,
    trace_id: Optional[str] = None,
) -> JSONResponse:
    """200 with warning - Low confidence / possible hallucination."""
    response_data = {
        **data,
        "_warning": "Low confidence response. Results may require verification.",
        "_confidence": confidence,
        "_trace_id": trace_id,
    }
    return JSONResponse(status_code=200, content=response_data)


# ---------------------------------------------------------------------------
# FastAPI Exception Handlers (register with app)
# ---------------------------------------------------------------------------


async def handle_database_unavailable(request: Request, exc: DatabaseUnavailableError):
    """Handle DatabaseUnavailableError."""
    logger.error("Database unavailable: %s", exc)
    return database_unavailable_response()


async def handle_agent_timeout(request: Request, exc: AgentTimeoutError):
    """Handle AgentTimeoutError."""
    logger.error("Agent timeout: %s", exc)
    return agent_timeout_response(str(exc))


async def handle_value_error(request: Request, exc: ValueError):
    """Handle ValueError as 400 Bad Request."""
    return validation_error_response(str(exc))


def register_error_handlers(app):
    """Register all custom exception handlers with a FastAPI app."""
    app.add_exception_handler(DatabaseUnavailableError, handle_database_unavailable)
    app.add_exception_handler(AgentTimeoutError, handle_agent_timeout)
    app.add_exception_handler(ValueError, handle_value_error)
