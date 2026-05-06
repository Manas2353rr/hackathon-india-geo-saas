"""
LangFuse integration for agent trace logging.

This module provides utilities for tracing agent invocations, API requests,
and other operations using the LangFuse observability platform.
"""

import uuid
from typing import Any, Dict, Optional, Callable
from functools import wraps
from datetime import datetime, timezone
import logging

from langfuse import Langfuse

from config.settings import get_settings


# Global LangFuse client instance
_langfuse_client: Optional[Langfuse] = None


def get_langfuse_client() -> Langfuse:
    """
    Get or create the global LangFuse client instance.
    
    Returns:
        Configured LangFuse client
        
    Example:
        >>> client = get_langfuse_client()
        >>> trace = client.trace(name="my_operation")
    """
    global _langfuse_client
    
    if _langfuse_client is None:
        settings = get_settings()
        _langfuse_client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
        
        logger = logging.getLogger(__name__)
        logger.info(f"LangFuse client initialized: host={settings.langfuse_host}")
    
    return _langfuse_client


class TraceContext:
    """
    Context manager for creating LangFuse traces.
    
    Usage:
        with TraceContext(name="validate_address", user_id="123") as trace:
            # Operations within this context will be traced
            result = perform_validation()
            trace.update(output=result)
    """
    
    def __init__(
        self,
        name: str,
        trace_id: Optional[str] = None,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[list[str]] = None,
    ):
        """
        Initialize trace context.
        
        Args:
            name: Name of the trace
            trace_id: Optional trace ID (generated if not provided)
            session_id: Optional session ID for grouping traces
            user_id: Optional user ID
            metadata: Optional metadata dictionary
            tags: Optional list of tags
        """
        self.name = name
        self.trace_id = trace_id or str(uuid.uuid4())
        self.session_id = session_id
        self.user_id = user_id
        self.metadata = metadata or {}
        self.tags = tags or []
        self.trace = None
        self.start_time = None
    
    def __enter__(self):
        """Enter the trace context and create a trace."""
        client = get_langfuse_client()
        self.start_time = datetime.now(timezone.utc)
        
        self.trace = client.trace(
            id=self.trace_id,
            name=self.name,
            session_id=self.session_id,
            user_id=self.user_id,
            metadata=self.metadata,
            tags=self.tags,
        )
        
        return self.trace
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit the trace context and finalize the trace."""
        if self.trace and exc_type:
            # Log error if exception occurred
            self.trace.update(
                level="ERROR",
                status_message=f"{exc_type.__name__}: {str(exc_val)}",
            )
        
        # Flush the trace
        client = get_langfuse_client()
        client.flush()


def trace_agent_invocation(
    agent_name: str,
    model: Optional[str] = None,
    session_id: Optional[str] = None,
):
    """
    Decorator for tracing agent invocations with LangFuse.
    
    Args:
        agent_name: Name of the agent being invoked
        model: Optional model name (e.g., "claude-opus-4-7")
        session_id: Optional session ID for grouping traces
        
    Example:
        @trace_agent_invocation(agent_name="KYC Agent", model="claude-sonnet-4-6")
        def validate_address(address: str) -> ValidationResult:
            # Agent logic here
            return result
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            trace_id = str(uuid.uuid4())
            
            # Extract input parameters for logging
            input_data = {
                "args": [str(arg) for arg in args],
                "kwargs": {k: str(v) for k, v in kwargs.items()},
            }
            
            metadata = {
                "agent_name": agent_name,
                "function": func.__name__,
            }
            
            if model:
                metadata["model"] = model
            
            with TraceContext(
                name=f"agent_invocation_{agent_name}",
                trace_id=trace_id,
                session_id=session_id,
                metadata=metadata,
                tags=["agent", agent_name],
            ) as trace:
                # Log input
                trace.update(input=input_data)
                
                # Execute function
                start_time = datetime.now(timezone.utc)
                try:
                    result = func(*args, **kwargs)
                    
                    # Log output
                    end_time = datetime.now(timezone.utc)
                    duration_ms = (end_time - start_time).total_seconds() * 1000
                    
                    trace.update(
                        output=str(result),
                        level="DEFAULT",
                        status_message="Success",
                        metadata={
                            **metadata,
                            "duration_ms": duration_ms,
                        },
                    )
                    
                    return result
                    
                except Exception as e:
                    # Log error
                    end_time = datetime.now(timezone.utc)
                    duration_ms = (end_time - start_time).total_seconds() * 1000
                    
                    trace.update(
                        level="ERROR",
                        status_message=f"Error: {type(e).__name__}: {str(e)}",
                        metadata={
                            **metadata,
                            "duration_ms": duration_ms,
                            "error_type": type(e).__name__,
                        },
                    )
                    
                    raise
        
        return wrapper
    return decorator


def trace_api_request(
    endpoint: str,
    method: str = "POST",
):
    """
    Decorator for tracing API requests with LangFuse.
    
    Args:
        endpoint: API endpoint path
        method: HTTP method (GET, POST, etc.)
        
    Example:
        @trace_api_request(endpoint="/api/v1/validate-address", method="POST")
        def validate_address_endpoint(request: AddressRequest):
            # API logic here
            return response
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            trace_id = str(uuid.uuid4())
            
            # Extract request ID if available
            request_id = kwargs.get("request_id") or trace_id
            
            metadata = {
                "endpoint": endpoint,
                "method": method,
                "function": func.__name__,
                "request_id": request_id,
            }
            
            with TraceContext(
                name=f"api_request_{endpoint}",
                trace_id=trace_id,
                metadata=metadata,
                tags=["api", method, endpoint],
            ) as trace:
                # Execute function
                start_time = datetime.now(timezone.utc)
                try:
                    result = func(*args, **kwargs)
                    
                    # Log success
                    end_time = datetime.now(timezone.utc)
                    duration_ms = (end_time - start_time).total_seconds() * 1000
                    
                    trace.update(
                        level="DEFAULT",
                        status_message="Success",
                        metadata={
                            **metadata,
                            "duration_ms": duration_ms,
                        },
                    )
                    
                    return result
                    
                except Exception as e:
                    # Log error
                    end_time = datetime.now(timezone.utc)
                    duration_ms = (end_time - start_time).total_seconds() * 1000
                    
                    trace.update(
                        level="ERROR",
                        status_message=f"Error: {type(e).__name__}: {str(e)}",
                        metadata={
                            **metadata,
                            "duration_ms": duration_ms,
                            "error_type": type(e).__name__,
                        },
                    )
                    
                    raise
        
        return wrapper
    return decorator


def create_trace(
    name: str,
    input_data: Optional[Dict[str, Any]] = None,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    tags: Optional[list[str]] = None,
) -> str:
    """
    Create a new trace and return its ID.
    
    Args:
        name: Name of the trace
        input_data: Optional input data to log
        session_id: Optional session ID for grouping traces
        user_id: Optional user ID
        metadata: Optional metadata dictionary
        tags: Optional list of tags
        
    Returns:
        Trace ID (UUID string)
        
    Example:
        >>> trace_id = create_trace(
        ...     name="validate_address",
        ...     input_data={"address": "123 Main St"},
        ...     session_id="session_123",
        ... )
    """
    client = get_langfuse_client()
    trace_id = str(uuid.uuid4())
    
    trace = client.trace(
        id=trace_id,
        name=name,
        session_id=session_id,
        user_id=user_id,
        metadata=metadata,
        tags=tags,
    )
    
    if input_data:
        trace.update(input=input_data)
    
    return trace_id


def update_trace(
    trace_id: str,
    output_data: Optional[Dict[str, Any]] = None,
    level: str = "DEFAULT",
    status_message: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Update an existing trace with output data and status.
    
    Args:
        trace_id: ID of the trace to update
        output_data: Optional output data to log
        level: Log level (DEFAULT, WARNING, ERROR)
        status_message: Optional status message
        metadata: Optional metadata to add
        
    Example:
        >>> update_trace(
        ...     trace_id="trace_123",
        ...     output_data={"result": "valid"},
        ...     level="DEFAULT",
        ...     status_message="Success",
        ... )
    """
    client = get_langfuse_client()
    
    # Note: LangFuse doesn't provide a direct way to update traces by ID
    # This is a placeholder for future implementation
    # In practice, you would use the trace object returned by create_trace
    logger = logging.getLogger(__name__)
    logger.warning(
        f"update_trace called with trace_id={trace_id}, but direct updates "
        "are not supported. Use TraceContext or decorators instead."
    )


def flush_traces() -> None:
    """
    Flush all pending traces to LangFuse.
    
    This should be called before application shutdown to ensure all traces
    are sent to the LangFuse server.
    
    Example:
        >>> flush_traces()
    """
    client = get_langfuse_client()
    client.flush()
    
    logger = logging.getLogger(__name__)
    logger.info("LangFuse traces flushed")
