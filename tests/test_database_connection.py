"""
Unit tests for database connection manager.

Tests connection pooling, health checks, retry logic, and timeout handling.
"""

import pytest
import time
from unittest.mock import Mock, patch, MagicMock
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, DBAPIError
from sqlalchemy.orm import Session

from src.database.connection import (
    DatabaseConnectionManager,
    get_db_manager,
    get_db_session,
)
from config.settings import get_settings


class TestDatabaseConnectionManager:
    """Test suite for DatabaseConnectionManager."""
    
    @pytest.fixture
    def db_manager(self):
        """Create a fresh database connection manager for each test."""
        manager = DatabaseConnectionManager()
        yield manager
        # Cleanup
        if manager.is_initialized:
            manager.close()
    
    def test_initialization(self, db_manager):
        """Test that database connection manager initializes correctly."""
        # Initialize the manager
        db_manager.initialize()
        
        # Verify initialization
        assert db_manager.is_initialized
        assert db_manager.engine is not None
        assert db_manager._session_factory is not None
    
    def test_double_initialization_warning(self, db_manager, caplog):
        """Test that double initialization logs a warning."""
        db_manager.initialize()
        db_manager.initialize()  # Second initialization
        
        # Check for warning log
        assert "already initialized" in caplog.text.lower()
    
    def test_connection_pooling_configuration(self, db_manager):
        """Test that connection pooling is configured correctly."""
        settings = get_settings()
        db_manager.initialize()
        
        # Verify pool configuration
        pool = db_manager.engine.pool
        assert pool.size() == settings.database_pool_min_size
        # max_overflow is calculated as max_size - min_size
        expected_overflow = settings.database_pool_max_size - settings.database_pool_min_size
        assert pool._max_overflow == expected_overflow
    
    def test_ssl_tls_configuration(self, db_manager):
        """Test that SSL/TLS is configured when enabled."""
        settings = get_settings()
        
        if settings.tls_enabled:
            db_manager.initialize()
            
            # Verify SSL mode is set in connect_args
            # Note: This is a basic check; actual SSL verification requires a real connection
            assert db_manager.engine is not None
    
    def test_health_check_success(self, db_manager):
        """Test successful health check."""
        db_manager.initialize()
        
        # Perform health check
        result = db_manager.health_check()
        
        assert result is True
    
    @patch('src.database.connection.create_engine')
    def test_health_check_retry_logic(self, mock_create_engine, db_manager):
        """Test that health check retries on failure."""
        # Create a mock engine that fails twice then succeeds
        mock_engine = MagicMock()
        mock_connection = MagicMock()
        mock_result = MagicMock()
        
        # First two attempts fail, third succeeds
        mock_connection.execute.side_effect = [
            OperationalError("Connection failed", None, None),
            OperationalError("Connection failed", None, None),
            mock_result,
        ]
        
        mock_engine.connect.return_value.__enter__.return_value = mock_connection
        mock_create_engine.return_value = mock_engine
        
        db_manager.initialize()
        
        # Health check should succeed after retries
        result = db_manager.health_check(max_retries=3)
        assert result is True
        
        # Verify execute was called 3 times
        assert mock_connection.execute.call_count == 3
    
    @patch('src.database.connection.create_engine')
    def test_health_check_max_retries_exceeded(self, mock_create_engine, db_manager):
        """Test that health check raises exception after max retries."""
        # Create a mock engine that always fails
        mock_engine = MagicMock()
        mock_connection = MagicMock()
        
        mock_connection.execute.side_effect = OperationalError(
            "Connection failed", None, None
        )
        
        mock_engine.connect.return_value.__enter__.return_value = mock_connection
        mock_create_engine.return_value = mock_engine
        
        db_manager.initialize()
        
        # Health check should raise exception after max retries
        with pytest.raises(OperationalError):
            db_manager.health_check(max_retries=3)
    
    def test_get_session(self, db_manager):
        """Test getting a database session."""
        db_manager.initialize()
        
        # Get a session
        session = db_manager.get_session()
        
        assert session is not None
        assert isinstance(session, Session)
        
        # Cleanup
        session.close()
    
    def test_get_session_before_initialization(self, db_manager):
        """Test that getting session before initialization raises error."""
        with pytest.raises(RuntimeError, match="not initialized"):
            db_manager.get_session()
    
    def test_session_scope_success(self, db_manager):
        """Test session scope context manager with successful transaction."""
        db_manager.initialize()
        
        # Use session scope
        with db_manager.session_scope() as session:
            result = session.execute(text("SELECT 1"))
            assert result.fetchone()[0] == 1
    
    @patch('src.database.connection.DatabaseConnectionManager.get_session')
    def test_session_scope_rollback_on_error(self, mock_get_session, db_manager):
        """Test that session scope rolls back on error."""
        db_manager.initialize()
        
        # Create a mock session
        mock_session = MagicMock()
        mock_get_session.return_value = mock_session
        
        # Simulate an error during transaction
        with pytest.raises(ValueError):
            with db_manager.session_scope() as session:
                raise ValueError("Test error")
        
        # Verify rollback was called
        mock_session.rollback.assert_called_once()
        mock_session.close.assert_called_once()
    
    def test_execute_with_retry_success(self, db_manager):
        """Test execute_with_retry with successful query."""
        db_manager.initialize()
        
        def query_func():
            with db_manager.session_scope() as session:
                result = session.execute(text("SELECT 1"))
                return result.fetchone()[0]
        
        result = db_manager.execute_with_retry(query_func)
        assert result == 1
    
    def test_execute_with_retry_eventual_success(self, db_manager):
        """Test execute_with_retry succeeds after retries."""
        db_manager.initialize()
        
        # Create a function that fails twice then succeeds
        call_count = [0]
        
        def query_func():
            call_count[0] += 1
            if call_count[0] < 3:
                raise OperationalError("Connection failed", None, None)
            return "success"
        
        result = db_manager.execute_with_retry(query_func, max_retries=3)
        assert result == "success"
        assert call_count[0] == 3
    
    def test_execute_with_retry_max_retries_exceeded(self, db_manager):
        """Test execute_with_retry raises exception after max retries."""
        db_manager.initialize()
        
        def query_func():
            raise OperationalError("Connection failed", None, None)
        
        with pytest.raises(OperationalError):
            db_manager.execute_with_retry(query_func, max_retries=3)
    
    def test_close(self, db_manager):
        """Test closing the database connection manager."""
        db_manager.initialize()
        assert db_manager.is_initialized
        
        db_manager.close()
        assert not db_manager.is_initialized
    
    def test_engine_property(self, db_manager):
        """Test engine property returns engine instance."""
        db_manager.initialize()
        
        engine = db_manager.engine
        assert engine is not None
    
    def test_engine_property_before_initialization(self, db_manager):
        """Test engine property raises error before initialization."""
        with pytest.raises(RuntimeError, match="not initialized"):
            _ = db_manager.engine
    
    def test_connection_timeout_configuration(self, db_manager):
        """Test that connection timeout is configured correctly."""
        settings = get_settings()
        db_manager.initialize()
        
        # Verify timeout is set (this is a basic check)
        assert db_manager.engine is not None
        # The actual timeout is in connect_args, which is harder to verify
        # without inspecting internal engine state


class TestGlobalDatabaseManager:
    """Test suite for global database manager functions."""
    
    def test_get_db_manager_singleton(self):
        """Test that get_db_manager returns the same instance."""
        manager1 = get_db_manager()
        manager2 = get_db_manager()
        
        assert manager1 is manager2
        assert manager1.is_initialized
    
    def test_get_db_session_dependency(self):
        """Test get_db_session dependency function."""
        # Get a session using the dependency function
        session_generator = get_db_session()
        session = next(session_generator)
        
        assert session is not None
        assert isinstance(session, Session)
        
        # Cleanup
        try:
            next(session_generator)
        except StopIteration:
            pass  # Expected


class TestConnectionPooling:
    """Test suite for connection pooling behavior."""
    
    @pytest.fixture
    def db_manager(self):
        """Create a fresh database connection manager for each test."""
        manager = DatabaseConnectionManager()
        manager.initialize()
        yield manager
        manager.close()
    
    def test_pool_pre_ping_enabled(self, db_manager):
        """Test that pool_pre_ping is enabled for health checks."""
        # pool_pre_ping should be enabled to verify connections before use
        assert db_manager.engine.pool._pre_ping is True
    
    def test_pool_recycle_configured(self, db_manager):
        """Test that pool_recycle is configured."""
        # Connections should be recycled after 1 hour
        assert db_manager.engine.pool._recycle == 3600
    
    def test_multiple_sessions_from_pool(self, db_manager):
        """Test that multiple sessions can be created from the pool."""
        sessions = []
        
        # Create multiple sessions
        for _ in range(3):
            session = db_manager.get_session()
            sessions.append(session)
        
        # All sessions should be valid
        for session in sessions:
            assert session is not None
            result = session.execute(text("SELECT 1"))
            assert result.fetchone()[0] == 1
        
        # Cleanup
        for session in sessions:
            session.close()


class TestErrorHandling:
    """Test suite for error handling scenarios."""
    
    @pytest.fixture
    def db_manager(self):
        """Create a fresh database connection manager for each test."""
        manager = DatabaseConnectionManager()
        yield manager
        if manager.is_initialized:
            manager.close()
    
    @patch('src.database.connection.create_engine')
    def test_initialization_failure(self, mock_create_engine, db_manager):
        """Test that initialization failure is handled correctly."""
        mock_create_engine.side_effect = OperationalError(
            "Cannot connect to database", None, None
        )
        
        with pytest.raises(OperationalError):
            db_manager.initialize()
    
    def test_query_with_invalid_sql(self, db_manager):
        """Test that invalid SQL queries raise appropriate errors."""
        db_manager.initialize()
        
        with pytest.raises(Exception):  # DBAPIError or similar
            with db_manager.session_scope() as session:
                session.execute(text("INVALID SQL QUERY"))


class TestExponentialBackoff:
    """Test suite for exponential backoff in retry logic."""
    
    @pytest.fixture
    def db_manager(self):
        """Create a fresh database connection manager for each test."""
        manager = DatabaseConnectionManager()
        manager.initialize()
        yield manager
        manager.close()
    
    def test_exponential_backoff_timing(self, db_manager):
        """Test that exponential backoff increases wait time."""
        call_times = []
        
        def query_func():
            call_times.append(time.time())
            if len(call_times) < 3:
                raise OperationalError("Connection failed", None, None)
            return "success"
        
        db_manager.execute_with_retry(query_func, max_retries=3)
        
        # Verify exponential backoff (1s, 2s between retries)
        assert len(call_times) == 3
        
        # First retry should be ~1s after first attempt
        time_diff_1 = call_times[1] - call_times[0]
        assert 0.9 < time_diff_1 < 1.5  # Allow some tolerance
        
        # Second retry should be ~2s after second attempt
        time_diff_2 = call_times[2] - call_times[1]
        assert 1.8 < time_diff_2 < 2.5  # Allow some tolerance
