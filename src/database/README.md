# Database Connection Manager

This module provides a robust PostgreSQL connection manager for NeonDB with connection pooling, health checks, and retry logic.

## Features

- **Connection Pooling**: Configurable min/max connections (default: 5-20)
- **SSL/TLS Support**: Secure connections to NeonDB with SSL/TLS
- **Health Checks**: Automatic connection health verification with `pool_pre_ping`
- **Retry Logic**: Exponential backoff retry for transient failures (max 3 attempts)
- **Timeout Handling**: Configurable connection timeout (default: 10s)
- **Session Management**: Context manager for transactional database operations

## Usage

### Basic Usage

```python
from src.database import get_db_manager

# Get the global database connection manager
db_manager = get_db_manager()

# Use session scope for transactional operations
with db_manager.session_scope() as session:
    result = session.execute(text("SELECT * FROM villages WHERE state = :state"), {"state": "Maharashtra"})
    villages = result.fetchall()
```

### FastAPI Dependency Injection

```python
from fastapi import Depends
from sqlalchemy.orm import Session
from src.database import get_db_session

@app.get("/villages")
def get_villages(db: Session = Depends(get_db_session)):
    result = db.execute(text("SELECT * FROM villages LIMIT 10"))
    return result.fetchall()
```

### Manual Session Management

```python
from src.database import get_db_manager

db_manager = get_db_manager()

# Get a session manually
session = db_manager.get_session()
try:
    result = session.execute(text("SELECT * FROM villages"))
    villages = result.fetchall()
    session.commit()
except Exception as e:
    session.rollback()
    raise
finally:
    session.close()
```

### Retry Logic for Transient Failures

```python
from src.database import get_db_manager

db_manager = get_db_manager()

def query_villages():
    with db_manager.session_scope() as session:
        result = session.execute(text("SELECT * FROM villages"))
        return result.fetchall()

# Execute with automatic retry (max 3 attempts with exponential backoff)
villages = db_manager.execute_with_retry(query_villages)
```

### Health Check

```python
from src.database import get_db_manager

db_manager = get_db_manager()

# Perform health check
is_healthy = db_manager.health_check(max_retries=3)
if is_healthy:
    print("Database connection is healthy")
else:
    print("Database connection failed")
```

## Configuration

The database connection manager uses settings from `config.settings`:

```python
# Database Configuration
NEON_DATABASE_URL=postgresql://user:password@host:5432/database
DATABASE_POOL_MIN_SIZE=5
DATABASE_POOL_MAX_SIZE=20
DATABASE_TIMEOUT=10

# Security
TLS_ENABLED=true
SSL_CERT_PATH=/path/to/cert.pem
SSL_KEY_PATH=/path/to/key.pem
```

## Connection Pooling

The connection manager uses SQLAlchemy's `QueuePool` with the following configuration:

- **pool_size**: Minimum number of connections (default: 5)
- **max_overflow**: Additional connections beyond pool_size (default: 15)
- **pool_pre_ping**: Verify connections before use (enabled)
- **pool_recycle**: Recycle connections after 1 hour (3600 seconds)

## SSL/TLS Configuration

When `TLS_ENABLED=true`, the connection manager configures SSL/TLS for NeonDB:

- **sslmode**: Set to `require` for secure connections
- **sslcert**: Path to SSL certificate (optional)
- **sslkey**: Path to SSL private key (optional)

## Error Handling

The connection manager implements robust error handling:

### Retry Logic

- **Max Retries**: 3 attempts by default
- **Backoff Strategy**: Exponential backoff (1s, 2s, 4s)
- **Retryable Errors**: `OperationalError`, `DBAPIError`

### Health Checks

- **Automatic**: `pool_pre_ping` verifies connections before use
- **Manual**: Call `health_check()` to verify database connectivity
- **Retry**: Health checks retry up to 3 times with exponential backoff

### Session Management

- **Automatic Commit**: Sessions commit on successful completion
- **Automatic Rollback**: Sessions rollback on exceptions
- **Automatic Close**: Sessions close in finally block

## Testing

Run the test suite:

```bash
pytest tests/test_database_connection.py -v
```

Test coverage includes:

- Connection pooling configuration
- SSL/TLS configuration
- Health check success and failure scenarios
- Retry logic with exponential backoff
- Session management and transactions
- Error handling and rollback
- Connection timeout handling

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    FastAPI Application                       │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│              DatabaseConnectionManager                       │
│  - Connection pooling (5-20 connections)                    │
│  - Health checks (pool_pre_ping)                            │
│  - Retry logic (exponential backoff)                        │
│  - Session management (context manager)                     │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                  SQLAlchemy Engine                           │
│  - QueuePool (min 5, max 20 connections)                    │
│  - SSL/TLS configuration                                    │
│  - Connection timeout (10s)                                 │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                    NeonDB PostgreSQL                         │
│  - 6+ lakh village records                                  │
│  - SSL/TLS encrypted connections                            │
└─────────────────────────────────────────────────────────────┘
```

## Best Practices

1. **Use Session Scope**: Always use `session_scope()` context manager for transactional operations
2. **Dependency Injection**: Use `get_db_session()` for FastAPI route handlers
3. **Retry Logic**: Use `execute_with_retry()` for operations that may fail transiently
4. **Health Checks**: Implement health check endpoints using `health_check()`
5. **Connection Limits**: Monitor connection pool usage and adjust pool size if needed
6. **SSL/TLS**: Always enable SSL/TLS in production environments
7. **Timeouts**: Configure appropriate timeout values for your use case

## Troubleshooting

### Connection Pool Exhausted

If you see "QueuePool limit exceeded" errors:

1. Increase `DATABASE_POOL_MAX_SIZE` in configuration
2. Ensure sessions are properly closed after use
3. Check for long-running queries blocking connections

### Connection Timeouts

If you see connection timeout errors:

1. Increase `DATABASE_TIMEOUT` in configuration
2. Check network connectivity to NeonDB
3. Verify database server is responsive

### SSL/TLS Errors

If you see SSL/TLS errors:

1. Verify `TLS_ENABLED=true` in configuration
2. Check SSL certificate paths are correct
3. Ensure NeonDB supports SSL/TLS connections

### Health Check Failures

If health checks fail:

1. Verify database credentials are correct
2. Check network connectivity to NeonDB
3. Verify database server is running
4. Check firewall rules allow connections

## Performance Considerations

- **Connection Pooling**: Reuses connections to reduce overhead
- **pool_pre_ping**: Adds small overhead but prevents stale connections
- **pool_recycle**: Prevents long-lived connections from becoming stale
- **Exponential Backoff**: Reduces load on database during transient failures
- **Session Lifecycle**: Proper session management prevents connection leaks

## Security Considerations

- **SSL/TLS**: Encrypts data in transit to NeonDB
- **Connection Timeout**: Prevents indefinite connection attempts
- **Parameterized Queries**: Use SQLAlchemy's text() with parameters to prevent SQL injection
- **Credential Management**: Store credentials in environment variables or AWS Secrets Manager
- **Read-Only Access**: Consider using read-only database users for agent queries
