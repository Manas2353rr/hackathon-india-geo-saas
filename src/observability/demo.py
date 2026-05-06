"""
Simple demonstration of observability features without requiring full configuration.
"""

import logging
import sys
from src.observability.logger import (
    JSONFormatter,
    TextFormatter,
    LogContext,
    _log_context,
)


def demo_json_formatter():
    """Demonstrate JSON formatter."""
    print("\n=== JSON Formatter Demo ===")
    
    # Create logger with JSON formatter
    logger = logging.getLogger("demo")
    logger.setLevel(logging.DEBUG)
    
    # Remove existing handlers
    logger.handlers.clear()
    
    # Add JSON handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    
    # Log messages
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")
    
    # Log with extra fields
    record = logger.makeRecord(
        logger.name,
        logging.INFO,
        "(demo)",
        0,
        "Message with extra fields",
        (),
        None,
    )
    record.extra_fields = {"request_id": "123", "user_id": "456"}
    logger.handle(record)


def demo_text_formatter():
    """Demonstrate text formatter."""
    print("\n=== Text Formatter Demo ===")
    
    # Create logger with text formatter
    logger = logging.getLogger("demo_text")
    logger.setLevel(logging.DEBUG)
    
    # Remove existing handlers
    logger.handlers.clear()
    
    # Add text handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(TextFormatter())
    logger.addHandler(handler)
    
    # Log messages
    logger.debug("This is a debug message")
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")


def demo_log_context():
    """Demonstrate LogContext."""
    print("\n=== LogContext Demo ===")
    
    # Clear context
    _log_context.set({})
    
    print("Without context:")
    print(f"  Context: {_log_context.get()}")
    
    print("\nWith context:")
    with LogContext(request_id="req_123", user_id="user_456"):
        print(f"  Context: {_log_context.get()}")
        
        print("\nNested context:")
        with LogContext(operation="validate"):
            print(f"  Context: {_log_context.get()}")
    
    print("\nAfter context:")
    print(f"  Context: {_log_context.get()}")


def demo_exception_logging():
    """Demonstrate exception logging."""
    print("\n=== Exception Logging Demo ===")
    
    # Create logger with JSON formatter
    logger = logging.getLogger("demo_exception")
    logger.setLevel(logging.ERROR)
    
    # Remove existing handlers
    logger.handlers.clear()
    
    # Add JSON handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    
    # Log exception
    try:
        result = 10 / 0
    except Exception as e:
        logger.error("Division by zero error", exc_info=True)


def main():
    """Run all demos."""
    print("=" * 60)
    print("Observability Module Demonstration")
    print("=" * 60)
    
    demo_json_formatter()
    demo_text_formatter()
    demo_log_context()
    demo_exception_logging()
    
    print("\n" + "=" * 60)
    print("Demonstration completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()
