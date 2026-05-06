"""
Structured logging module with JSON output support.

This module provides a centralized logging configuration with support for
both JSON and text formats, contextual logging, and request/response tracking.
"""

import logging
import sys
import json
from typing import Any, Dict, Optional
from datetime import datetime, timezone
from contextvars import ContextVar
from functools import wraps
import traceback

from config.settings import get_settings


# Context variable for storing request-scoped logging context
_log_context: ContextVar[Dict[str, Any]] = ContextVar("log_context", default={})


class JSONFormatter(logging.Formatter):
    """
    Custom JSON formatter for structured logging.
    
    Outputs log records as JSON objects with timestamp, level, message,
    and any additional context fields.
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """
        Format a log record as JSON.
        
        Args:
            record: The log record to format
            
        Returns:
            JSON string representation of the log record
        """
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = {
                "type": record.exc_info[0].__name__,
                "message": str(record.exc_info[1]),
                "traceback": traceback.format_exception(*record.exc_info),
            }
        
        # Add extra fields from the record
        if hasattr(record, "extra_fields"):
            log_data.update(record.extra_fields)
        
        # Add context from ContextVar
        context = _log_context.get()
        if context:
            log_data["context"] = context
        
        return json.dumps(log_data)


class TextFormatter(logging.Formatter):
    """
    Custom text formatter for human-readable logging.
    
    Outputs log records in a readable format with colors for different log levels.
    """
    
    # ANSI color codes
    COLORS = {
        "DEBUG": "\033[36m",      # Cyan
        "INFO": "\033[32m",       # Green
        "WARNING": "\033[33m",    # Yellow
        "ERROR": "\033[31m",      # Red
        "CRITICAL": "\033[35m",   # Magenta
        "RESET": "\033[0m",       # Reset
    }
    
    def format(self, record: logging.LogRecord) -> str:
        """
        Format a log record as colored text.
        
        Args:
            record: The log record to format
            
        Returns:
            Formatted text string with ANSI color codes
        """
        color = self.COLORS.get(record.levelname, self.COLORS["RESET"])
        reset = self.COLORS["RESET"]
        
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        
        log_line = (
            f"{color}[{timestamp}] {record.levelname:8s}{reset} "
            f"{record.name} - {record.getMessage()}"
        )
        
        # Add exception info if present
        if record.exc_info:
            log_line += f"\n{self.formatException(record.exc_info)}"
        
        return log_line


class LogContext:
    """
    Context manager for adding contextual information to logs.
    
    Usage:
        with LogContext(request_id="123", user_id="456"):
            logger.info("Processing request")
            # Logs will include request_id and user_id
    """
    
    def __init__(self, **kwargs: Any):
        """
        Initialize log context with key-value pairs.
        
        Args:
            **kwargs: Context fields to add to logs
        """
        self.context = kwargs
        self.token = None
    
    def __enter__(self):
        """Enter the context and set context variables."""
        current_context = _log_context.get().copy()
        current_context.update(self.context)
        self.token = _log_context.set(current_context)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit the context and restore previous context."""
        if self.token:
            _log_context.reset(self.token)


def setup_logging() -> None:
    """
    Configure application-wide logging based on settings.
    
    This function should be called once at application startup to configure
    the root logger with appropriate handlers and formatters.
    """
    settings = get_settings()
    
    # Get log level from settings
    log_level = getattr(logging, settings.log_level.upper())
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    
    # Set formatter based on log format setting
    if settings.log_format.lower() == "json":
        formatter = JSONFormatter()
    else:
        formatter = TextFormatter()
    
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # Log startup message
    logger = logging.getLogger(__name__)
    logger.info(
        f"Logging configured: level={settings.log_level}, format={settings.log_format}"
    )


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the specified name.
    
    Args:
        name: Logger name (typically __name__ of the calling module)
        
    Returns:
        Configured logger instance
        
    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Application started")
    """
    return logging.getLogger(name)


def log_request(
    logger: logging.Logger,
    method: str,
    path: str,
    request_id: Optional[str] = None,
    **kwargs: Any,
) -> None:
    """
    Log an incoming API request with structured data.
    
    Args:
        logger: Logger instance to use
        method: HTTP method (GET, POST, etc.)
        path: Request path
        request_id: Optional request ID for correlation
        **kwargs: Additional fields to include in the log
    """
    extra_fields = {
        "event_type": "request",
        "http_method": method,
        "http_path": path,
        **kwargs,
    }
    
    if request_id:
        extra_fields["request_id"] = request_id
    
    # Create a log record with extra fields
    record = logger.makeRecord(
        logger.name,
        logging.INFO,
        "(log_request)",
        0,
        f"Incoming request: {method} {path}",
        (),
        None,
    )
    record.extra_fields = extra_fields
    logger.handle(record)


def log_response(
    logger: logging.Logger,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    request_id: Optional[str] = None,
    **kwargs: Any,
) -> None:
    """
    Log an API response with structured data.
    
    Args:
        logger: Logger instance to use
        method: HTTP method (GET, POST, etc.)
        path: Request path
        status_code: HTTP status code
        duration_ms: Request duration in milliseconds
        request_id: Optional request ID for correlation
        **kwargs: Additional fields to include in the log
    """
    extra_fields = {
        "event_type": "response",
        "http_method": method,
        "http_path": path,
        "http_status": status_code,
        "duration_ms": duration_ms,
        **kwargs,
    }
    
    if request_id:
        extra_fields["request_id"] = request_id
    
    # Determine log level based on status code
    if status_code >= 500:
        level = logging.ERROR
    elif status_code >= 400:
        level = logging.WARNING
    else:
        level = logging.INFO
    
    # Create a log record with extra fields
    record = logger.makeRecord(
        logger.name,
        level,
        "(log_response)",
        0,
        f"Response: {method} {path} - {status_code} ({duration_ms:.2f}ms)",
        (),
        None,
    )
    record.extra_fields = extra_fields
    logger.handle(record)


def log_error(
    logger: logging.Logger,
    error: Exception,
    context: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> None:
    """
    Log an error with exception details and context.
    
    Args:
        logger: Logger instance to use
        error: Exception that occurred
        context: Optional context dictionary
        **kwargs: Additional fields to include in the log
    """
    extra_fields = {
        "event_type": "error",
        "error_type": type(error).__name__,
        "error_message": str(error),
        **kwargs,
    }
    
    if context:
        extra_fields["error_context"] = context
    
    # Create a log record with extra fields and exception info
    record = logger.makeRecord(
        logger.name,
        logging.ERROR,
        "(log_error)",
        0,
        f"Error occurred: {type(error).__name__}: {str(error)}",
        (),
        (type(error), error, error.__traceback__),
    )
    record.extra_fields = extra_fields
    logger.handle(record)


def log_with_context(**context_fields: Any):
    """
    Decorator to add context fields to all logs within a function.
    
    Args:
        **context_fields: Context fields to add
        
    Example:
        @log_with_context(operation="validate_address")
        def validate_address(address: str):
            logger.info("Validating address")
            # Log will include operation="validate_address"
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            with LogContext(**context_fields):
                return func(*args, **kwargs)
        return wrapper
    return decorator
