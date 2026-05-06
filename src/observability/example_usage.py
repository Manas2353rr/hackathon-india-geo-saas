"""
Example usage of the observability module.

This file demonstrates how to use the logging and tracing features
in the India Geo SaaS Platform.
"""

from src.observability import (
    setup_logging,
    get_logger,
    LogContext,
    log_request,
    log_response,
    log_error,
    log_with_context,
    trace_agent_invocation,
    trace_api_request,
    TraceContext,
    create_trace,
    flush_traces,
)


def example_basic_logging():
    """Example: Basic logging usage."""
    print("\n=== Example: Basic Logging ===")
    
    # Initialize logging
    setup_logging()
    
    # Get a logger
    logger = get_logger(__name__)
    
    # Log at different levels
    logger.debug("This is a debug message")
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")


def example_contextual_logging():
    """Example: Using LogContext for contextual logging."""
    print("\n=== Example: Contextual Logging ===")
    
    logger = get_logger(__name__)
    
    # Add context to logs
    with LogContext(request_id="req_123", user_id="user_456"):
        logger.info("Processing user request")
        logger.info("Validating input")
        # All logs within this context will include request_id and user_id


def example_request_response_logging():
    """Example: Logging API requests and responses."""
    print("\n=== Example: Request/Response Logging ===")
    
    logger = get_logger(__name__)
    
    # Log incoming request
    log_request(
        logger,
        method="POST",
        path="/api/v1/validate-address",
        request_id="req_123",
        user_id="user_456",
        client_ip="192.168.1.1",
    )
    
    # Simulate processing
    import time
    start_time = time.time()
    time.sleep(0.1)  # Simulate work
    duration_ms = (time.time() - start_time) * 1000
    
    # Log response
    log_response(
        logger,
        method="POST",
        path="/api/v1/validate-address",
        status_code=200,
        duration_ms=duration_ms,
        request_id="req_123",
    )


def example_error_logging():
    """Example: Logging errors with context."""
    print("\n=== Example: Error Logging ===")
    
    logger = get_logger(__name__)
    
    try:
        # Simulate an error
        result = 10 / 0
    except Exception as e:
        log_error(
            logger,
            e,
            context={
                "operation": "divide",
                "numerator": 10,
                "denominator": 0,
            },
            request_id="req_123",
        )


def example_decorator_logging():
    """Example: Using decorators for automatic context."""
    print("\n=== Example: Decorator Logging ===")
    
    logger = get_logger(__name__)
    
    @log_with_context(operation="validate_address", component="kyc_agent")
    def validate_address(address: str):
        logger.info(f"Validating address: {address}")
        # All logs will include operation and component
        return {"valid": True, "confidence": 0.95}
    
    result = validate_address("123 Main St, Mumbai, Maharashtra")
    logger.info(f"Validation result: {result}")


def example_agent_tracing():
    """Example: Tracing agent invocations."""
    print("\n=== Example: Agent Tracing ===")
    
    @trace_agent_invocation(
        agent_name="KYC Agent",
        model="claude-sonnet-4-6",
        session_id="session_123",
    )
    def validate_address_agent(address: str, pincode: str):
        """Simulate KYC agent validation."""
        import time
        time.sleep(0.1)  # Simulate processing
        
        return {
            "valid": True,
            "confidence": 0.95,
            "matched_village": "Mumbai",
            "district": "Mumbai Suburban",
            "state": "Maharashtra",
        }
    
    result = validate_address_agent(
        address="123 Main St, Mumbai",
        pincode="400001",
    )
    print(f"Agent result: {result}")


def example_api_tracing():
    """Example: Tracing API requests."""
    print("\n=== Example: API Tracing ===")
    
    @trace_api_request(
        endpoint="/api/v1/validate-address",
        method="POST",
    )
    def validate_address_endpoint(address: str, pincode: str):
        """Simulate API endpoint."""
        import time
        time.sleep(0.1)  # Simulate processing
        
        return {
            "status": "success",
            "data": {
                "valid": True,
                "confidence": 0.95,
            },
        }
    
    result = validate_address_endpoint(
        address="123 Main St, Mumbai",
        pincode="400001",
    )
    print(f"API result: {result}")


def example_manual_tracing():
    """Example: Manual trace creation and management."""
    print("\n=== Example: Manual Tracing ===")
    
    # Using TraceContext
    with TraceContext(
        name="validate_address_flow",
        session_id="session_123",
        user_id="user_456",
        metadata={
            "agent": "KYC Agent",
            "operation": "address_validation",
        },
        tags=["validation", "kyc", "address"],
    ) as trace:
        # Perform operations
        import time
        time.sleep(0.1)
        
        # Update trace with results
        trace.update(
            output={
                "valid": True,
                "confidence": 0.95,
            },
            level="DEFAULT",
            status_message="Validation successful",
        )


def example_create_trace():
    """Example: Creating traces programmatically."""
    print("\n=== Example: Create Trace ===")
    
    # Create a trace
    trace_id = create_trace(
        name="financial_scoring",
        input_data={
            "district": "Mumbai Suburban",
            "state": "Maharashtra",
        },
        session_id="session_123",
        metadata={
            "agent": "Financial Inclusion Agent",
        },
        tags=["scoring", "financial"],
    )
    
    print(f"Created trace: {trace_id}")
    
    # Perform operations...
    import time
    time.sleep(0.1)
    
    # Note: In practice, you would update the trace with results
    # This requires keeping a reference to the trace object


def example_nested_contexts():
    """Example: Nested logging contexts."""
    print("\n=== Example: Nested Contexts ===")
    
    logger = get_logger(__name__)
    
    with LogContext(request_id="req_123"):
        logger.info("Outer context")
        
        with LogContext(operation="validate"):
            logger.info("Inner context - validate")
            # Logs include both request_id and operation
        
        with LogContext(operation="score"):
            logger.info("Inner context - score")
            # Logs include request_id and operation (score)
        
        logger.info("Back to outer context")
        # Logs include only request_id


def example_multi_agent_orchestration():
    """Example: Tracing multi-agent orchestration."""
    print("\n=== Example: Multi-Agent Orchestration ===")
    
    logger = get_logger(__name__)
    
    @trace_agent_invocation(agent_name="Orchestrator", model="claude-opus-4-7")
    def orchestrator_agent(query: str, session_id: str):
        """Simulate orchestrator agent."""
        logger.info(f"Processing query: {query}")
        
        # Call KYC agent
        kyc_result = kyc_agent("Mumbai", session_id)
        
        # Call Financial agent
        fin_result = financial_agent("Mumbai Suburban", session_id)
        
        # Synthesize response
        return {
            "query": query,
            "kyc_result": kyc_result,
            "financial_result": fin_result,
            "synthesized_response": "Mumbai is a valid location with good financial inclusion.",
        }
    
    @trace_agent_invocation(agent_name="KYC Agent", model="claude-sonnet-4-6")
    def kyc_agent(location: str, session_id: str):
        """Simulate KYC agent."""
        import time
        time.sleep(0.05)
        return {"valid": True, "confidence": 0.95}
    
    @trace_agent_invocation(agent_name="Financial Agent", model="claude-sonnet-4-6")
    def financial_agent(district: str, session_id: str):
        """Simulate financial inclusion agent."""
        import time
        time.sleep(0.05)
        return {"inclusion_score": 0.85, "unbanked_zones": []}
    
    result = orchestrator_agent(
        query="What is the financial inclusion status of Mumbai?",
        session_id="session_123",
    )
    print(f"Orchestration result: {result}")


def example_error_tracing():
    """Example: Tracing errors in agent invocations."""
    print("\n=== Example: Error Tracing ===")
    
    @trace_agent_invocation(agent_name="Test Agent", model="test-model")
    def failing_agent(input_data: str):
        """Simulate an agent that fails."""
        if input_data == "error":
            raise ValueError("Invalid input data")
        return {"result": "success"}
    
    # Successful call
    try:
        result = failing_agent("valid")
        print(f"Success: {result}")
    except Exception as e:
        print(f"Error: {e}")
    
    # Failing call
    try:
        result = failing_agent("error")
        print(f"Success: {result}")
    except Exception as e:
        print(f"Error caught: {e}")
        # Error is automatically traced


def main():
    """Run all examples."""
    print("=" * 60)
    print("Observability Module Examples")
    print("=" * 60)
    
    # Note: Some examples require LangFuse credentials to be configured
    # in the environment. For demonstration purposes, we'll run the
    # logging examples which don't require external services.
    
    example_basic_logging()
    example_contextual_logging()
    example_request_response_logging()
    example_error_logging()
    example_decorator_logging()
    example_nested_contexts()
    
    # Uncomment these if you have LangFuse configured:
    # example_agent_tracing()
    # example_api_tracing()
    # example_manual_tracing()
    # example_create_trace()
    # example_multi_agent_orchestration()
    # example_error_tracing()
    
    # Flush traces before exit
    print("\n=== Flushing Traces ===")
    try:
        flush_traces()
        print("Traces flushed successfully")
    except Exception as e:
        print(f"Note: LangFuse not configured - {e}")
    
    print("\n" + "=" * 60)
    print("Examples completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()
