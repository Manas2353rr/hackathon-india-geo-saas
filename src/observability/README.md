# Observability Module

This module provides comprehensive logging and tracing capabilities for the India Geo SaaS Platform, including structured JSON logging and LangFuse integration for agent trace logging.

## Features

- **Structured Logging**: JSON and text formatters for consistent log output
- **Contextual Logging**: Add context fields to logs within a scope
- **Request/Response Tracking**: Utilities for logging API requests and responses
- **LangFuse Integration**: Trace agent invocations and API requests
- **Multiple Log Levels**: DEBUG, INFO, WARNING, ERROR, CRITICAL
- **Exception Handling**: Automatic exception logging with stack traces

## Quick Start

### Setting Up Logging

```python
from src.observability import setup_logging, get_logger

# Initialize logging at application startup
setup_logging()

# Get a logger for your module
logger = get_logger(__name__)

# Log messages
logger.info("Application started")
logger.debug("Debug information")
logger.warning("Warning message")
logger.error("Error occurred")
```

### Using Log Context

```python
from src.observability import LogContext, get_logger

logger = get_logger(__name__)

# Add context to all logs within a scope
with LogContext(request_id="123", user_id="456"):
    logger.info("Processing request")
    # Logs will include request_id and user_id
```

### Logging Requests and Responses

```python
from src.observability import log_request, log_response, get_logger

logger = get_logger(__name__)

# Log incoming request
log_request(
    logger,
    method="POST",
    path="/api/v1/validate-address",
    request_id="req_123",
    user_id="user_456",
)

# Log response
log_response(
    logger,
    method="POST",
    path="/api/v1/validate-address",
    status_code=200,
    duration_ms=123.45,
    request_id="req_123",
)
```

### Logging Errors

```python
from src.observability import log_error, get_logger

logger = get_logger(__name__)

try:
    # Some operation
    result = perform_operation()
except Exception as e:
    log_error(
        logger,
        e,
        context={"operation": "validate_address", "input": "test"},
        request_id="req_123",
    )
    raise
```

### Using Decorators for Context

```python
from src.observability import log_with_context, get_logger

logger = get_logger(__name__)

@log_with_context(operation="validate_address")
def validate_address(address: str):
    logger.info("Validating address")
    # All logs will include operation="validate_address"
    return result
```

## LangFuse Tracing

### Tracing Agent Invocations

```python
from src.observability import trace_agent_invocation

@trace_agent_invocation(
    agent_name="KYC Agent",
    model="claude-sonnet-4-6",
    session_id="session_123",
)
def validate_address(address: str) -> ValidationResult:
    # Agent logic here
    result = perform_validation(address)
    return result
```

### Tracing API Requests

```python
from src.observability import trace_api_request

@trace_api_request(
    endpoint="/api/v1/validate-address",
    method="POST",
)
def validate_address_endpoint(request: AddressRequest):
    # API logic here
    result = process_request(request)
    return result
```

### Manual Trace Creation

```python
from src.observability import TraceContext

with TraceContext(
    name="validate_address",
    session_id="session_123",
    metadata={"agent": "KYC Agent"},
    tags=["validation", "kyc"],
) as trace:
    # Perform operations
    result = validate_address(address)
    
    # Update trace with output
    trace.update(output={"result": result})
```

### Creating and Managing Traces

```python
from src.observability import create_trace, flush_traces

# Create a trace
trace_id = create_trace(
    name="validate_address",
    input_data={"address": "123 Main St"},
    session_id="session_123",
    metadata={"agent": "KYC Agent"},
    tags=["validation"],
)

# Perform operations...

# Flush traces before shutdown
flush_traces()
```

## Configuration

Logging and tracing are configured through environment variables:

```env
# Logging Configuration
LOG_LEVEL=INFO                          # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_FORMAT=json                         # json or text

# LangFuse Configuration
LANGFUSE_PUBLIC_KEY=your_public_key
LANGFUSE_SECRET_KEY=your_secret_key
LANGFUSE_HOST=https://cloud.langfuse.com
```

## Log Formats

### JSON Format

```json
{
  "timestamp": "2024-01-15T10:30:45.123456Z",
  "level": "INFO",
  "logger": "src.api.endpoints",
  "message": "Incoming request: POST /api/v1/validate-address",
  "module": "endpoints",
  "function": "validate_address",
  "line": 42,
  "event_type": "request",
  "http_method": "POST",
  "http_path": "/api/v1/validate-address",
  "request_id": "req_123",
  "context": {
    "user_id": "user_456"
  }
}
```

### Text Format

```
[2024-01-15 10:30:45] INFO     src.api.endpoints - Incoming request: POST /api/v1/validate-address
```

## Best Practices

1. **Initialize Logging Early**: Call `setup_logging()` at application startup
2. **Use Module Loggers**: Always use `get_logger(__name__)` for module-specific loggers
3. **Add Context**: Use `LogContext` to add request-scoped information
4. **Log Structured Data**: Use the utility functions for consistent log structure
5. **Trace Agent Calls**: Always use `@trace_agent_invocation` for agent functions
6. **Flush on Shutdown**: Call `flush_traces()` before application shutdown
7. **Use Appropriate Levels**: 
   - DEBUG: Detailed diagnostic information
   - INFO: General informational messages
   - WARNING: Warning messages for potentially harmful situations
   - ERROR: Error messages for serious problems
   - CRITICAL: Critical messages for very serious errors

## Error Handling

The observability module handles errors gracefully:

- **Logging Errors**: Exceptions are automatically captured with stack traces
- **Trace Errors**: Failed operations are logged to LangFuse with error details
- **Fallback**: If LangFuse is unavailable, operations continue without tracing

## Performance Considerations

- **Async Flushing**: LangFuse traces are flushed asynchronously
- **Minimal Overhead**: Logging is optimized for minimal performance impact
- **Buffering**: Traces are buffered and sent in batches
- **Context Variables**: Use Python's contextvars for thread-safe context

## Testing

Run tests with pytest:

```bash
pytest tests/test_observability.py -v
```

## Examples

See `src/observability/example_usage.py` for complete examples of all features.
