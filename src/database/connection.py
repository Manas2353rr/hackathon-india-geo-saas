"""
PostgreSQL connection manager with connection pooling and health checks.

This module implements a robust database connection manager for NeonDB
with SSL/TLS support, connection pooling, health checks, and retry logic.
"""

import logging
import time
from contextlib import contextmanager
from typing import Generator, Optional
from functools import lru_cache

from sqlalchemy import create_engine, text, event, pool
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import OperationalError, DBAPIError
from sqlalchemy.pool import QueuePool

from config.settings import get_settings


logger = logging.getLogger(__name__)


class DatabaseConnectionManager:
    """
    Manages PostgreSQL database connections with pooling and health checks.
    
    Features:
    - Connection pooling (configurable min/max connections)
    - SSL/TLS support for NeonDB
    - Connection health checks
    - Automatic retry logic with exponential backoff
    - Connection timeout handling
    """
    
    def __init__(self):
        """Initialize the database connection manager."""
        self.settings = get_settings()
        self._engine: Optional[Engine] = None
        self._session_factory: Optional[sessionmaker] = None
        self._initialized = False
    
    def initialize(self) -> None:
        """
        Initialize the database engine and session factory.
        
        This method creates the SQLAlchemy engine with connection pooling
        and configures SSL/TLS for NeonDB connections.
        
        Raises:
            OperationalError: If database connection cannot be established
        """
        if self._initialized:
            logger.warning("Database connection manager already initialized")
            return
        
        try:
            # Convert Pydantic PostgresDsn to string
            database_url = str(self.settings.neon_database_url)
            
            # Configure connection arguments for SSL/TLS
            connect_args = {
                "connect_timeout": self.settings.database_timeout,
            }
            
            # Enable SSL/TLS for NeonDB if configured
            if self.settings.tls_enabled:
                connect_args["sslmode"] = "require"
                
                # Add SSL certificate paths if provided
                if self.settings.ssl_cert_path:
                    connect_args["sslcert"] = self.settings.ssl_cert_path
                if self.settings.ssl_key_path:
                    connect_args["sslkey"] = self.settings.ssl_key_path
            
            # Create SQLAlchemy engine with connection pooling
            self._engine = create_engine(
                database_url,
                poolclass=QueuePool,
                pool_size=self.settings.database_pool_min_size,
                max_overflow=self.settings.database_pool_max_size - self.settings.database_pool_min_size,
                pool_pre_ping=True,  # Enable connection health checks
                pool_recycle=3600,  # Recycle connections after 1 hour
                echo=self.settings.debug,  # Log SQL queries in debug mode
                connect_args=connect_args,
            )
            
            # Register event listeners for connection lifecycle
            self._register_event_listeners()
            
            # Create session factory
            self._session_factory = sessionmaker(
                bind=self._engine,
                autocommit=False,
                autoflush=False,
                expire_on_commit=False,
            )
            
            # Verify connection with health check (non-fatal)
            try:
                self.health_check(max_retries=1)
            except Exception as e:
                logger.warning(
                    "Database health check failed during initialization "
                    "(will retry on first query): %s", e
                )
            
            self._initialized = True
            logger.info(
                f"Database connection manager initialized successfully "
                f"(pool_size={self.settings.database_pool_min_size}, "
                f"max_overflow={self.settings.database_pool_max_size - self.settings.database_pool_min_size})"
            )
            
        except Exception as e:
            # Still mark as initialized so the engine/session factory are usable
            # even if the initial health check failed
            if self._engine and self._session_factory:
                self._initialized = True
                logger.warning(
                    "Database connection manager initialized with warnings: %s", e
                )
            else:
                logger.error("Failed to initialize database connection manager: %s", e)
                raise
    
    def _register_event_listeners(self) -> None:
        """Register SQLAlchemy event listeners for connection lifecycle."""
        if not self._engine:
            return
        
        @event.listens_for(self._engine, "connect")
        def receive_connect(dbapi_conn, connection_record):
            """Log when a new connection is established."""
            logger.debug("New database connection established")
        
        @event.listens_for(self._engine, "checkout")
        def receive_checkout(dbapi_conn, connection_record, connection_proxy):
            """Log when a connection is checked out from the pool."""
            logger.debug("Connection checked out from pool")
        
        @event.listens_for(self._engine, "checkin")
        def receive_checkin(dbapi_conn, connection_record):
            """Log when a connection is returned to the pool."""
            logger.debug("Connection returned to pool")
    
    def health_check(self, max_retries: int = 3) -> bool:
        """
        Perform a health check on the database connection.
        
        Args:
            max_retries: Maximum number of retry attempts (default: 3)
        
        Returns:
            bool: True if connection is healthy, False otherwise
        
        Raises:
            OperationalError: If connection fails after all retries
        """
        if not self._engine:
            raise RuntimeError("Database engine not initialized")
        
        retry_count = 0
        backoff_seconds = 1
        
        while retry_count < max_retries:
            try:
                # Execute a simple query to verify connection
                with self._engine.connect() as conn:
                    result = conn.execute(text("SELECT 1"))
                    result.fetchone()
                
                logger.info("Database health check passed")
                return True
            
            except (OperationalError, DBAPIError) as e:
                retry_count += 1
                
                if retry_count >= max_retries:
                    logger.error(
                        f"Database health check failed after {max_retries} attempts: {e}"
                    )
                    raise
                
                logger.warning(
                    f"Database health check failed (attempt {retry_count}/{max_retries}), "
                    f"retrying in {backoff_seconds}s: {e}"
                )
                
                time.sleep(backoff_seconds)
                backoff_seconds *= 2  # Exponential backoff
        
        return False
    
    def get_session(self) -> Session:
        """
        Get a new database session.
        
        Returns:
            Session: SQLAlchemy session instance
        
        Raises:
            RuntimeError: If session factory is not initialized
        """
        if not self._session_factory:
            raise RuntimeError("Database session factory not initialized")
        
        return self._session_factory()
    
    @contextmanager
    def session_scope(self) -> Generator[Session, None, None]:
        """
        Provide a transactional scope for database operations.
        
        This context manager automatically handles session lifecycle,
        commits on success, and rolls back on errors.
        
        Yields:
            Session: SQLAlchemy session instance
        
        Example:
            >>> with db_manager.session_scope() as session:
            ...     result = session.execute(text("SELECT * FROM villages"))
            ...     # Session is automatically committed on success
        """
        session = self.get_session()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database transaction failed, rolling back: {e}")
            raise
        finally:
            session.close()
    
    def execute_with_retry(
        self,
        query_func,
        max_retries: int = 3,
        *args,
        **kwargs
    ):
        """
        Execute a database query with automatic retry logic.
        
        Args:
            query_func: Function that executes the database query
            max_retries: Maximum number of retry attempts (default: 3)
            *args: Positional arguments to pass to query_func
            **kwargs: Keyword arguments to pass to query_func
        
        Returns:
            Result of query_func execution
        
        Raises:
            OperationalError: If query fails after all retries
        """
        retry_count = 0
        backoff_seconds = 1
        
        while retry_count < max_retries:
            try:
                return query_func(*args, **kwargs)
            
            except (OperationalError, DBAPIError) as e:
                retry_count += 1
                
                if retry_count >= max_retries:
                    logger.error(
                        f"Database query failed after {max_retries} attempts: {e}"
                    )
                    raise
                
                logger.warning(
                    f"Database query failed (attempt {retry_count}/{max_retries}), "
                    f"retrying in {backoff_seconds}s: {e}"
                )
                
                time.sleep(backoff_seconds)
                backoff_seconds *= 2  # Exponential backoff
    
    def close(self) -> None:
        """
        Close the database engine and dispose of the connection pool.
        
        This method should be called when shutting down the application
        to ensure all connections are properly closed.
        """
        if self._engine:
            self._engine.dispose()
            logger.info("Database connection pool disposed")
            self._initialized = False
    
    @property
    def engine(self) -> Engine:
        """
        Get the SQLAlchemy engine instance.
        
        Returns:
            Engine: SQLAlchemy engine
        
        Raises:
            RuntimeError: If engine is not initialized
        """
        if not self._engine:
            raise RuntimeError("Database engine not initialized")
        return self._engine
    
    @property
    def is_initialized(self) -> bool:
        """Check if the connection manager is initialized."""
        return self._initialized


# Global database connection manager instance
_db_manager: Optional[DatabaseConnectionManager] = None


@lru_cache()
def get_db_manager() -> DatabaseConnectionManager:
    """
    Get the global database connection manager instance.
    
    This function creates and initializes the database connection manager
    on first call, and returns the cached instance on subsequent calls.
    The initialization is non-fatal — the manager is returned even if
    the initial health check fails (it will retry on first query).
    
    Returns:
        DatabaseConnectionManager: Global database connection manager
    
    Example:
        >>> from src.database import get_db_manager
        >>> db_manager = get_db_manager()
        >>> with db_manager.session_scope() as session:
        ...     result = session.execute(text("SELECT * FROM villages"))
    """
    global _db_manager
    
    if _db_manager is None:
        _db_manager = DatabaseConnectionManager()
        _db_manager.initialize()
    
    return _db_manager


def get_db_session() -> Generator[Session, None, None]:
    """
    Dependency function for FastAPI to inject database sessions.
    
    This function is designed to be used with FastAPI's dependency injection
    system to provide database sessions to route handlers.
    
    Yields:
        Session: SQLAlchemy session instance
    
    Example:
        >>> from fastapi import Depends
        >>> from src.database import get_db_session
        >>> 
        >>> @app.get("/villages")
        >>> def get_villages(db: Session = Depends(get_db_session)):
        ...     result = db.execute(text("SELECT * FROM villages"))
        ...     return result.fetchall()
    """
    db_manager = get_db_manager()
    session = db_manager.get_session()
    try:
        yield session
    finally:
        session.close()
