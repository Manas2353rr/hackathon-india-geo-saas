"""
Unit tests for observability module (logging and tracing).
"""

import pytest
import logging
import json
from unittest.mock import Mock, patch, MagicMock
from io import StringIO

from src.observability.logger import (
    JSONFormatter,
    TextFormatter,
    LogContext,
    setup_logging,
    get_logger,
    log_request,
    log_response,
    log_error,
    log_with_context,
    _log_context,
)
from src.observability.tracing import (
    get_langfuse_client,
    TraceContext,
    trace_agent_invocation,
    trace_api_request,
    create_trace,
    flush_traces,
)


class TestJSONFormatter:
    """Test cases for JSONFormatter."""
    
    def test_format_basic_log(self):
        """Test formatting a basic log record as JSON."""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_func"
        
        result = formatter.format(record)
        log_data = json.loads(result)
        
        assert log_data["level"] == "INFO"
        assert log_data["logger"] == "test_logger"
        assert log_data["message"] == "Test message"
        assert log_data["module"] == "test"
        assert log_data["function"] == "test_func"
        assert log_data["line"] == 10
        assert "timestamp" in log_data
    
    def test_format_log_with_exception(self):
        """Test formatting a log record with exception info."""
        formatter = JSONFormatter()
        
        try:
            raise ValueError("Test error")
        except ValueError:
            import sys
            exc_info = sys.exc_info()
        
        record = logging.LogRecord(
            name="test_logger",
            level=logging.ERROR,
            pathname="test.py",
            lineno=10,
            msg="Error occurred",
            args=(),
            exc_info=exc_info,
        )
        record.module = "test"
        record.funcName = "test_func"
        
        result = formatter.format(record)
        log_data = json.loads(result)
        
        assert log_data["level"] == "ERROR"
        assert "exception" in log_data
        assert log_data["exception"]["type"] == "ValueError"
        assert log_data["exception"]["message"] == "Test error"
        assert "traceback" in log_data["exception"]
    
    def test_format_log_with_extra_fields(self):
        """Test formatting a log record with extra fields."""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_func"
        record.extra_fields = {"request_id": "123", "user_id": "456"}
        
        result = formatter.format(record)
        log_data = json.loads(result)
        
        assert log_data["request_id"] == "123"
        assert log_data["user_id"] == "456"


class TestTextFormatter:
    """Test cases for TextFormatter."""
    
    def test_format_basic_log(self):
        """Test formatting a basic log record as text."""
        formatter = TextFormatter()
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_func"
        
        result = formatter.format(record)
        
        assert "INFO" in result
        assert "test_logger" in result
        assert "Test message" in result
        assert "\033[32m" in result  # Green color for INFO
    
    def test_format_error_log(self):
        """Test formatting an error log record."""
        formatter = TextFormatter()
        record = logging.LogRecord(
            name="test_logger",
            level=logging.ERROR,
            pathname="test.py",
            lineno=10,
            msg="Error message",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_func"
        
        result = formatter.format(record)
        
        assert "ERROR" in result
        assert "Error message" in result
        assert "\033[31m" in result  # Red color for ERROR


class TestLogContext:
    """Test cases for LogContext."""
    
    def test_context_manager(self):
        """Test LogContext as a context manager."""
        # Clear any existing context
        _log_context.set({})
        
        with LogContext(request_id="123", user_id="456"):
            context = _log_context.get()
            assert context["request_id"] == "123"
            assert context["user_id"] == "456"
        
        # Context should be cleared after exiting
        context = _log_context.get()
        assert "request_id" not in context
        assert "user_id" not in context
    
    def test_nested_contexts(self):
        """Test nested LogContext managers."""
        _log_context.set({})
        
        with LogContext(request_id="123"):
            assert _log_context.get()["request_id"] == "123"
            
            with LogContext(user_id="456"):
                context = _log_context.get()
                assert context["request_id"] == "123"
                assert context["user_id"] == "456"
            
            # Inner context should be removed
            context = _log_context.get()
            assert context["request_id"] == "123"
            assert "user_id" not in context


class TestSetupLogging:
    """Test cases for setup_logging function."""
    
    @patch("src.observability.logger.get_settings")
    def test_setup_logging_json_format(self, mock_get_settings):
        """Test setting up logging with JSON format."""
        mock_settings = Mock()
        mock_settings.log_level = "INFO"
        mock_settings.log_format = "json"
        mock_get_settings.return_value = mock_settings
        
        setup_logging()
        
        root_logger = logging.getLogger()
        assert root_logger.level == logging.INFO
        assert len(root_logger.handlers) > 0
        assert isinstance(root_logger.handlers[0].formatter, JSONFormatter)
    
    @patch("src.observability.logger.get_settings")
    def test_setup_logging_text_format(self, mock_get_settings):
        """Test setting up logging with text format."""
        mock_settings = Mock()
        mock_settings.log_level = "DEBUG"
        mock_settings.log_format = "text"
        mock_get_settings.return_value = mock_settings
        
        setup_logging()
        
        root_logger = logging.getLogger()
        assert root_logger.level == logging.DEBUG
        assert isinstance(root_logger.handlers[0].formatter, TextFormatter)


class TestLogUtilities:
    """Test cases for logging utility functions."""
    
    def test_get_logger(self):
        """Test getting a logger instance."""
        logger = get_logger("test_module")
        assert isinstance(logger, logging.Logger)
        assert logger.name == "test_module"
    
    def test_log_request(self):
        """Test logging an API request."""
        logger = get_logger("test")
        
        with patch.object(logger, "handle") as mock_handle:
            log_request(
                logger,
                method="POST",
                path="/api/v1/test",
                request_id="123",
                user_id="456",
            )
            
            assert mock_handle.called
            record = mock_handle.call_args[0][0]
            assert record.extra_fields["event_type"] == "request"
            assert record.extra_fields["http_method"] == "POST"
            assert record.extra_fields["http_path"] == "/api/v1/test"
            assert record.extra_fields["request_id"] == "123"
            assert record.extra_fields["user_id"] == "456"
    
    def test_log_response_success(self):
        """Test logging a successful API response."""
        logger = get_logger("test")
        
        with patch.object(logger, "handle") as mock_handle:
            log_response(
                logger,
                method="POST",
                path="/api/v1/test",
                status_code=200,
                duration_ms=123.45,
                request_id="123",
            )
            
            assert mock_handle.called
            record = mock_handle.call_args[0][0]
            assert record.levelno == logging.INFO
            assert record.extra_fields["event_type"] == "response"
            assert record.extra_fields["http_status"] == 200
            assert record.extra_fields["duration_ms"] == 123.45
    
    def test_log_response_error(self):
        """Test logging an error API response."""
        logger = get_logger("test")
        
        with patch.object(logger, "handle") as mock_handle:
            log_response(
                logger,
                method="POST",
                path="/api/v1/test",
                status_code=500,
                duration_ms=50.0,
            )
            
            assert mock_handle.called
            record = mock_handle.call_args[0][0]
            assert record.levelno == logging.ERROR
            assert record.extra_fields["http_status"] == 500
    
    def test_log_error(self):
        """Test logging an error with exception."""
        logger = get_logger("test")
        error = ValueError("Test error")
        
        with patch.object(logger, "handle") as mock_handle:
            log_error(
                logger,
                error,
                context={"operation": "test_op"},
                request_id="123",
            )
            
            assert mock_handle.called
            record = mock_handle.call_args[0][0]
            assert record.levelno == logging.ERROR
            assert record.extra_fields["event_type"] == "error"
            assert record.extra_fields["error_type"] == "ValueError"
            assert record.extra_fields["error_message"] == "Test error"
            assert record.extra_fields["error_context"]["operation"] == "test_op"
    
    def test_log_with_context_decorator(self):
        """Test log_with_context decorator."""
        _log_context.set({})
        
        @log_with_context(operation="test_operation")
        def test_function():
            context = _log_context.get()
            return context
        
        result = test_function()
        assert result["operation"] == "test_operation"
        
        # Context should be cleared after function returns
        context = _log_context.get()
        assert "operation" not in context


class TestLangFuseIntegration:
    """Test cases for LangFuse tracing integration."""
    
    @patch("src.observability.tracing.Langfuse")
    @patch("src.observability.tracing.get_settings")
    def test_get_langfuse_client(self, mock_get_settings, mock_langfuse):
        """Test getting LangFuse client instance."""
        mock_settings = Mock()
        mock_settings.langfuse_public_key = "test_public_key"
        mock_settings.langfuse_secret_key = "test_secret_key"
        mock_settings.langfuse_host = "https://test.langfuse.com"
        mock_get_settings.return_value = mock_settings
        
        # Reset global client
        import src.observability.tracing as tracing_module
        tracing_module._langfuse_client = None
        
        client = get_langfuse_client()
        
        assert mock_langfuse.called
        mock_langfuse.assert_called_with(
            public_key="test_public_key",
            secret_key="test_secret_key",
            host="https://test.langfuse.com",
        )
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_trace_context_manager(self, mock_get_client):
        """Test TraceContext as a context manager."""
        mock_client = Mock()
        mock_trace = Mock()
        mock_client.trace.return_value = mock_trace
        mock_get_client.return_value = mock_client
        
        with TraceContext(
            name="test_trace",
            session_id="session_123",
            metadata={"key": "value"},
        ) as trace:
            assert trace == mock_trace
        
        assert mock_client.trace.called
        assert mock_client.flush.called
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_trace_agent_invocation_decorator(self, mock_get_client):
        """Test trace_agent_invocation decorator."""
        mock_client = Mock()
        mock_trace = Mock()
        mock_client.trace.return_value = mock_trace
        mock_get_client.return_value = mock_client
        
        @trace_agent_invocation(agent_name="TestAgent", model="test-model")
        def test_function(arg1, arg2):
            return f"{arg1}-{arg2}"
        
        result = test_function("hello", "world")
        
        assert result == "hello-world"
        assert mock_client.trace.called
        assert mock_trace.update.called
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_trace_agent_invocation_with_error(self, mock_get_client):
        """Test trace_agent_invocation decorator with error."""
        mock_client = Mock()
        mock_trace = Mock()
        mock_client.trace.return_value = mock_trace
        mock_get_client.return_value = mock_client
        
        @trace_agent_invocation(agent_name="TestAgent")
        def test_function():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            test_function()
        
        # Verify error was logged
        assert mock_trace.update.called
        update_calls = [call[1] for call in mock_trace.update.call_args_list]
        error_logged = any("ERROR" in str(call) for call in update_calls)
        assert error_logged
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_trace_api_request_decorator(self, mock_get_client):
        """Test trace_api_request decorator."""
        mock_client = Mock()
        mock_trace = Mock()
        mock_client.trace.return_value = mock_trace
        mock_get_client.return_value = mock_client
        
        @trace_api_request(endpoint="/api/v1/test", method="POST")
        def test_endpoint(data):
            return {"result": data}
        
        result = test_endpoint("test_data")
        
        assert result == {"result": "test_data"}
        assert mock_client.trace.called
        assert mock_trace.update.called
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_create_trace(self, mock_get_client):
        """Test creating a trace."""
        mock_client = Mock()
        mock_trace = Mock()
        mock_client.trace.return_value = mock_trace
        mock_get_client.return_value = mock_client
        
        trace_id = create_trace(
            name="test_trace",
            input_data={"key": "value"},
            session_id="session_123",
        )
        
        assert isinstance(trace_id, str)
        assert mock_client.trace.called
        assert mock_trace.update.called
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_flush_traces(self, mock_get_client):
        """Test flushing traces."""
        mock_client = Mock()
        mock_get_client.return_value = mock_client
        
        flush_traces()
        
        assert mock_client.flush.called


class TestLogLevels:
    """Test cases for different log levels."""
    
    def test_debug_level(self):
        """Test DEBUG log level."""
        logger = get_logger("test")
        logger.setLevel(logging.DEBUG)
        
        with patch.object(logger, "handle") as mock_handle:
            logger.debug("Debug message")
            assert mock_handle.called
    
    def test_info_level(self):
        """Test INFO log level."""
        logger = get_logger("test")
        logger.setLevel(logging.INFO)
        
        with patch.object(logger, "handle") as mock_handle:
            logger.info("Info message")
            assert mock_handle.called
    
    def test_warning_level(self):
        """Test WARNING log level."""
        logger = get_logger("test")
        logger.setLevel(logging.WARNING)
        
        with patch.object(logger, "handle") as mock_handle:
            logger.warning("Warning message")
            assert mock_handle.called
    
    def test_error_level(self):
        """Test ERROR log level."""
        logger = get_logger("test")
        logger.setLevel(logging.ERROR)
        
        with patch.object(logger, "handle") as mock_handle:
            logger.error("Error message")
            assert mock_handle.called


class TestEdgeCases:
    """Test edge cases and error scenarios."""
    
    def test_log_context_with_empty_dict(self):
        """Test LogContext with empty dictionary."""
        _log_context.set({})
        
        with LogContext():
            context = _log_context.get()
            assert context == {}
    
    def test_json_formatter_with_none_values(self):
        """Test JSONFormatter handles None values."""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_func"
        record.extra_fields = {"key": None}
        
        result = formatter.format(record)
        log_data = json.loads(result)
        
        assert log_data["key"] is None
    
    @patch("src.observability.tracing.get_langfuse_client")
    def test_trace_context_with_exception(self, mock_get_client):
        """Test TraceContext handles exceptions properly."""
        mock_client = Mock()
        mock_trace = Mock()
        mock_client.trace.return_value = mock_trace
        mock_get_client.return_value = mock_client
        
        with pytest.raises(ValueError):
            with TraceContext(name="test_trace") as trace:
                raise ValueError("Test error")
        
        # Verify error was logged to trace
        assert mock_trace.update.called
        update_call = mock_trace.update.call_args[1]
        assert update_call["level"] == "ERROR"
