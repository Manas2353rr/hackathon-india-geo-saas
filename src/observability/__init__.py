"""
Observability module for logging and tracing.

This module provides structured logging with JSON output and LangFuse integration
for agent trace logging.
"""

from src.observability.logger import (
    get_logger,
    setup_logging,
    LogContext,
    log_request,
    log_response,
    log_error,
    log_with_context,
)
from src.observability.tracing import (
    get_langfuse_client,
    trace_agent_invocation,
    trace_api_request,
    TraceContext,
    create_trace,
    flush_traces,
)

__all__ = [
    "get_logger",
    "setup_logging",
    "LogContext",
    "log_request",
    "log_response",
    "log_error",
    "log_with_context",
    "get_langfuse_client",
    "trace_agent_invocation",
    "trace_api_request",
    "TraceContext",
    "create_trace",
    "flush_traces",
]
