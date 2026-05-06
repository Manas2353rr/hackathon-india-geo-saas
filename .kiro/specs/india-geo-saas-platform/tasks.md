# Implementation Plan: India Geo SaaS Platform

## Overview

This implementation plan breaks down the India Geo SaaS Platform into discrete, actionable coding tasks. The platform is a multi-agent Open Banking API Intelligence system built with Python, FastAPI, Amazon Bedrock agents, and NeonDB PostgreSQL. The implementation follows a bottom-up approach: infrastructure setup → data layer → agents → API layer → frontend → testing → deployment.

## Tasks

- [x] 1. Project scaffolding and infrastructure setup
  - [x] 1.1 Initialize Python project with Poetry/pip
    - Create project directory structure: `src/`, `tests/`, `config/`, `docker/`
    - Initialize `pyproject.toml` or `requirements.txt` with core dependencies
    - Set up `.env.example` file with required environment variables
    - Create `.gitignore` for Python projects
    - _Requirements: Core infrastructure setup_
  
  - [x] 1.2 Configure environment variables and secrets management
    - Create environment variable schema for NeonDB connection, Bedrock credentials, API keys
    - Set up AWS Secrets Manager integration for production secrets
    - Implement configuration loader using `python-dotenv` and Pydantic settings
    - _Requirements: Security and configuration management_
  
  - [x] 1.3 Set up logging and observability infrastructure
    - Configure Python logging with structured JSON output
    - Integrate LangFuse SDK for agent trace logging
    - Create logging utilities for request/response tracking
    - Set up log levels (DEBUG, INFO, WARNING, ERROR)
    - _Requirements: Observability and monitoring_

- [x] 2. NeonDB PostgreSQL connection and data layer
  - [x] 2.1 Implement PostgreSQL connection manager
    - Create SQLAlchemy engine with connection pooling (min 5, max 20 connections)
    - Configure SSL/TLS for NeonDB connections
    - Implement connection health checks and retry logic
    - Add connection timeout handling (10s timeout)
    - _Requirements: Database connectivity and reliability_
  
  - [x] 2.2 Define SQLAlchemy ORM models
    - Create `VillageRecord` model matching database schema
    - Add indexes on `pincode`, `state`, `district` columns
    - Implement full-text search index on `village_name` for fuzzy matching
    - Define validation constraints (latitude/longitude ranges, pincode format)
    - _Requirements: Data model definition and validation_
  
  - [x] 2.3 Implement database query repository
    - Create `VillageRepository` class with methods: `query_villages()`, `fuzzy_search_village()`, `get_village_by_pincode()`, `get_district_metrics()`, `aggregate_by_state()`
    - Use parameterized queries to prevent SQL injection
    - Implement fuzzy matching using PostgreSQL `pg_trgm` extension or `fuzzywuzzy` library
    - Add query result caching for frequently accessed data
    - _Requirements: Data access layer with security and performance_
  
  - [ ]* 2.4 Write unit tests for database layer
    - Test connection pooling and failover handling
    - Test fuzzy search accuracy with known village name variations
    - Test query parameterization and SQL injection prevention
    - Test aggregation queries for district and state metrics
    - _Requirements: Database layer reliability_

- [x] 3. PostgreSQL MCP Server implementation
  - [x] 3.1 Create PostgreSQL MCP server
    - Implement MCP server following Model Context Protocol specification
    - Expose tools: `queryVillages`, `fuzzySearchVillage`, `getVillageByPincode`, `getDistrictMetrics`, `aggregateByState`
    - Configure read-only database access for security
    - Add input validation and sanitization for all MCP tool parameters
    - _Requirements: MCP integration for agent data access_
  
  - [x] 3.2 Implement MCP tool handlers
    - Create handler functions for each MCP tool
    - Map MCP tool calls to `VillageRepository` methods
    - Implement error handling and response formatting
    - Add logging for all MCP tool invocations
    - _Requirements: MCP tool functionality_
  
  - [ ]* 3.3 Write integration tests for MCP server
    - Test MCP server startup and tool registration
    - Test each MCP tool with valid and invalid inputs
    - Test error handling for database connection failures
    - Test MCP response format compliance
    - _Requirements: MCP server reliability_

- [x] 4. Checkpoint - Verify data layer and MCP server
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Pydantic data models and validation
  - [x] 5.1 Implement core data models
    - Create Pydantic models: `AddressInput`, `ValidationResult`, `VillageMatch`, `GeoHierarchy`
    - Add field validators for pincode format, latitude/longitude ranges, state names
    - Implement custom validators for Indian address components
    - _Requirements: Data validation and type safety_
  
  - [x] 5.2 Implement financial inclusion data models
    - Create Pydantic models: `InclusionScore`, `PMJDYMetrics`, `UnbankedZone`, `DistrictRanking`
    - Add validators for score ranges (0.0 to 1.0), density metrics (>= 0.0)
    - Implement RBI zone enum: `["rural", "semi-urban", "urban", "metro"]`
    - _Requirements: Financial scoring data structures_
  
  - [x] 5.3 Implement API request/response models
    - Create Pydantic models: `QueryRequest`, `OrchestratorResponse`, `AddressRequest`, `AddressResponse`, `ScoringRequest`, `ScoringResponse`
    - Add validation for query length (max 1000 chars), session IDs (UUID format)
    - Implement OpenAPI schema annotations for API documentation
    - _Requirements: API contract definition_
  
  - [ ]* 5.4 Write property tests for data models
    - **Property 1: Confidence score bounds** - All confidence scores are between 0.0 and 1.0
    - **Validates: Data model validation rules**
    - Use Hypothesis to generate random valid and invalid inputs
    - Test that all validators reject invalid data appropriately
    - _Requirements: Data model correctness_

- [x] 6. KYC Address Validation Agent implementation
  - [x] 6.1 Create KYC Agent with Bedrock AgentCore
    - Initialize Bedrock agent with Claude Sonnet 4.6 model
    - Configure agent with system prompt for KYC address validation
    - Register PostgreSQL MCP server as agent tool
    - Set agent timeout to 30 seconds
    - _Requirements: KYC agent infrastructure_
  
  - [x] 6.2 Implement KYC agent business logic
    - Create `KYCAddressAgent` class with methods: `validate_address()`, `resolve_pincode()`, `fuzzy_match_village()`, `get_confidence_score()`, `tag_rbi_zone()`
    - Implement confidence scoring algorithm based on fuzzy match quality
    - Implement RBI zone classification logic (rural/semi-urban/urban/metro)
    - Add LangFuse trace logging for all agent invocations
    - _Requirements: KYC validation functionality_
  
  - [x] 6.3 Implement fuzzy matching and confidence scoring
    - Use `rapidfuzz` or `fuzzywuzzy` for village name matching
    - Calculate confidence scores based on Levenshtein distance and contextual matches
    - Return top 5 alternative matches sorted by confidence
    - Mark addresses as valid if confidence >= 0.7
    - _Requirements: Fuzzy matching accuracy_
  
  - [ ]* 6.4 Write unit tests for KYC agent
    - Test address validation with exact matches
    - Test fuzzy matching with common spelling variations
    - Test confidence score calculation accuracy
    - Test RBI zone classification for known districts
    - _Requirements: KYC agent correctness_
  
  - [ ]* 6.5 Write property tests for KYC agent
    - **Property 2: Address resolution idempotency** - Resolving the same address multiple times returns identical results
    - **Validates: KYC agent consistency**
    - **Property 3: Fuzzy match consistency** - Higher edit distance returns lower confidence
    - **Validates: Fuzzy matching algorithm correctness**
    - _Requirements: KYC agent reliability_

- [x] 7. Financial Inclusion Scoring Agent implementation
  - [x] 7.1 Create Financial Inclusion Agent with Bedrock AgentCore
    - Initialize Bedrock agent with Claude Sonnet 4.6 model
    - Configure agent with system prompt for financial inclusion analysis
    - Register PostgreSQL MCP server as agent tool
    - Set agent timeout to 30 seconds
    - _Requirements: Financial scoring agent infrastructure_
  
  - [x] 7.2 Implement financial scoring business logic
    - Create `FinancialInclusionAgent` class with methods: `score_district()`, `identify_unbanked_zones()`, `get_pmjdy_coverage()`, `tag_priority_sector_lending()`, `rank_districts_for_expansion()`
    - Implement composite inclusion score calculation (branch density + ATM density + PMJDY coverage)
    - Implement unbanked zone identification (score < 0.5 threshold)
    - Add LangFuse trace logging for all agent invocations
    - _Requirements: Financial inclusion scoring functionality_
  
  - [x] 7.3 Implement district ranking and expansion recommendations
    - Calculate branch density per 100k population
    - Calculate ATM density per 100k population
    - Estimate unbanked population based on PMJDY coverage gaps
    - Rank districts by expansion opportunity (lowest scores first)
    - _Requirements: Expansion planning logic_
  
  - [ ]* 7.4 Write unit tests for Financial Inclusion agent
    - Test inclusion score calculation with known district data
    - Test PMJDY coverage computation
    - Test unbanked zone identification thresholds
    - Test district ranking algorithms
    - _Requirements: Financial scoring correctness_
  
  - [ ]* 7.5 Write property tests for Financial Inclusion agent
    - **Property 4: Inclusion score monotonicity** - Districts with more bank branches have higher inclusion scores
    - **Validates: Scoring algorithm correctness**
    - **Property 5: Score bounds** - All inclusion scores are between 0.0 and 1.0
    - **Validates: Score calculation validity**
    - _Requirements: Financial scoring reliability_

- [x] 8. Orchestrator Agent implementation
  - [x] 8.1 Create Orchestrator Agent with Bedrock AgentCore
    - Initialize Bedrock agent with Claude Opus 4.7 model
    - Configure agent with system prompt for query routing and orchestration
    - Register KYC Agent and Financial Inclusion Agent as sub-agent tools
    - Register Strands Agents MCP, AWS Documentation MCP, AgentCore MCP
    - Set agent timeout to 30 seconds
    - _Requirements: Orchestrator agent infrastructure_
  
  - [x] 8.2 Implement orchestration and routing logic
    - Create `OrchestratorAgent` class with methods: `process_query()`, `route_to_kyc_agent()`, `route_to_fin_agent()`, `synthesize_response()`, `maintain_session_memory()`
    - Implement query intent classification (KYC vs Financial vs Both)
    - Implement parallel invocation of sub-agents when both are needed
    - Add session memory management with 30-minute TTL
    - _Requirements: Multi-agent orchestration_
  
  - [x] 8.3 Implement response synthesis and session management
    - Combine results from multiple agents into coherent natural language responses
    - Maintain conversation context across multi-turn interactions
    - Store session state in memory with UUID-based session IDs
    - Add LangFuse trace logging with trace ID correlation
    - _Requirements: Response synthesis and session handling_
  
  - [ ]* 8.4 Write integration tests for Orchestrator agent
    - Test single-agent routing (KYC only, Financial only)
    - Test multi-agent orchestration (both agents invoked)
    - Test session memory persistence across turns
    - Test response synthesis quality
    - _Requirements: Orchestrator reliability_

- [x] 9. Checkpoint - Verify all agents are functional
  - Ensure all tests pass, ask the user if questions arise.

- [x] 10. FastAPI backend implementation
  - [x] 10.1 Create FastAPI application and middleware
    - Initialize FastAPI app with OpenAPI documentation
    - Configure CORS middleware for frontend access
    - Implement request/response logging middleware
    - Add error handling middleware with exception mapping
    - _Requirements: API infrastructure_
  
  - [x] 10.2 Implement authentication and rate limiting
    - Create API key authentication middleware
    - Implement token bucket rate limiting (100 req/min default, 1000 req/min premium)
    - Store API keys hashed with bcrypt in secure database
    - Add burst allowance (20 requests in 1 second)
    - Return HTTP 401 for invalid keys, HTTP 429 for rate limit exceeded
    - _Requirements: API security and rate limiting_
  
  - [x] 10.3 Implement KYC validation endpoints
    - Create POST `/api/v1/validate-address` endpoint
    - Create GET `/api/v1/resolve-pincode/{pincode}` endpoint
    - Route requests to KYC Agent
    - Transform agent responses to API-compliant JSON
    - Add request validation using Pydantic models
    - _Requirements: KYC API endpoints_
  
  - [x] 10.4 Implement financial scoring endpoints
    - Create POST `/api/v1/score-district` endpoint
    - Create POST `/api/v1/identify-unbanked-zones` endpoint
    - Route requests to Financial Inclusion Agent
    - Transform agent responses to API-compliant JSON
    - Add request validation using Pydantic models
    - _Requirements: Financial scoring API endpoints_
  
  - [x] 10.5 Implement orchestrator endpoints
    - Create POST `/api/v1/query` endpoint for natural language queries
    - Create POST `/api/v1/enrich-village` endpoint for comprehensive village profiles
    - Route requests to Orchestrator Agent
    - Handle session ID creation and management
    - Add trace ID generation for LangFuse correlation
    - _Requirements: Orchestrator API endpoints_
  
  - [x] 10.6 Implement health check and monitoring endpoints
    - Create GET `/health` endpoint with database connectivity check
    - Create GET `/api/v1/status` endpoint with agent health status
    - Return HTTP 200 for healthy, HTTP 503 for unhealthy
    - _Requirements: API monitoring_
  
  - [ ]* 10.7 Write unit tests for API endpoints
    - Test request validation and error responses
    - Test authentication and rate limiting enforcement
    - Test response format compliance with OpenAPI schema
    - Test error handling for edge cases
    - _Requirements: API correctness_
  
  - [ ]* 10.8 Write property tests for API layer
    - **Property 6: API response schema compliance** - All API responses match OpenAPI schema
    - **Validates: API contract adherence**
    - Use Hypothesis to generate random valid API requests
    - _Requirements: API reliability_

- [x] 11. Error handling and resilience implementation
  - [x] 11.1 Implement database error handling
    - Add exponential backoff retry logic (3 attempts) for connection failures
    - Implement fallback to cached data when database is unavailable
    - Return HTTP 503 with "Database temporarily unavailable" message
    - Add alerting for persistent database failures
    - _Requirements: Database resilience_
  
  - [x] 11.2 Implement agent error handling
    - Handle agent timeouts (30s) with HTTP 504 response
    - Implement partial result returns when available
    - Add hallucination detection by cross-checking responses against database
    - Flag low-confidence responses (< 0.5) with warning
    - _Requirements: Agent resilience_
  
  - [x] 11.3 Implement API error responses
    - Create standardized error response format with error codes
    - Map exceptions to appropriate HTTP status codes
    - Add detailed error messages for debugging
    - Implement `Retry-After` header for rate limit responses
    - _Requirements: API error handling_

- [x] 12. Caching layer implementation
  - [x] 12.1 Set up Redis caching infrastructure
    - Configure Redis connection with connection pooling
    - Implement cache key generation strategy
    - Add cache TTL configuration (pincode: 24h, district scores: 6h, RBI zones: static)
    - _Requirements: Performance optimization_
  
  - [x] 12.2 Implement caching for frequently accessed data
    - Cache pincode → geo hierarchy mappings
    - Cache district inclusion scores
    - Cache fuzzy match results for common village names
    - Cache RBI zone classifications
    - Add cache invalidation logic for data updates
    - _Requirements: Query performance_
  
  - [ ]* 12.3 Write tests for caching layer
    - Test cache hit/miss scenarios
    - Test cache TTL expiration
    - Test cache invalidation
    - Test fallback to database when cache unavailable
    - _Requirements: Caching reliability_

- [x] 13. Checkpoint - Verify backend API is fully functional
  - Ensure all tests pass, ask the user if questions arise.

- [x] 14. React dashboard frontend implementation
  - [x] 14.1 Initialize React project with TypeScript
    - Create React app with TypeScript template
    - Set up project structure: `src/components/`, `src/services/`, `src/types/`
    - Configure Tailwind CSS for styling
    - Set up React Query for data fetching
    - _Requirements: Frontend infrastructure_
  
  - [x] 14.2 Implement API client service
    - Create Axios client with base URL configuration
    - Implement API key authentication headers
    - Add request/response interceptors for error handling
    - Create TypeScript interfaces matching backend API models
    - _Requirements: Frontend-backend integration_
  
  - [x] 14.3 Implement address validation UI
    - Create address input form component
    - Implement validation result display with confidence scores
    - Show alternative matches when ambiguous
    - Display RBI zone classification
    - Add error handling and loading states
    - _Requirements: KYC validation UI_
  
  - [x] 14.4 Implement financial inclusion dashboard
    - Create district scoring visualization with Recharts
    - Implement unbanked zone map display
    - Show PMJDY coverage metrics
    - Display district rankings for expansion
    - Add filtering and sorting capabilities
    - _Requirements: Financial inclusion UI_
  
  - [x] 14.5 Implement natural language query interface
    - Create chat-style query input component
    - Display orchestrator responses with agent invocation details
    - Show session history for multi-turn conversations
    - Add loading indicators for long-running queries
    - _Requirements: Orchestrator UI_
  
  - [ ]* 14.6 Write frontend component tests
    - Test form validation and submission
    - Test API error handling and display
    - Test data visualization rendering
    - Test session management
    - _Requirements: Frontend reliability_

- [ ] 15. Docker containerization and deployment
  - [x] 15.1 Create Dockerfile for FastAPI backend
    - Create multi-stage Dockerfile for Python application
    - Install dependencies and copy application code
    - Configure Uvicorn server with production settings
    - Expose port 8000 for API access
    - _Requirements: Backend containerization_
  
  - [ ] 15.2 Create Dockerfile for React frontend
    - Create multi-stage Dockerfile with build and serve stages
    - Build React app for production
    - Serve static files with nginx
    - Expose port 80 for web access
    - _Requirements: Frontend containerization_
  
  - [x] 15.3 Create Docker Compose configuration
    - Define services: FastAPI backend, React frontend, Redis cache
    - Configure environment variables and secrets
    - Set up networking between services
    - Add health checks for all services
    - _Requirements: Local development environment_
  
  - [x] 15.4 Create AgentCore deployment configuration
    - Create AgentCore deployment manifest for Bedrock agents
    - Configure agent runtime settings and resource limits
    - Set up MCP server connections
    - Add environment-specific configurations (dev, staging, prod)
    - _Requirements: Agent deployment_

- [ ] 16. Integration testing and end-to-end testing
  - [ ]* 16.1 Write end-to-end address validation flow test
    - Test: API request → FastAPI → Orchestrator → KYC Agent → PostgreSQL MCP → NeonDB
    - Verify response contains valid VillageRecord with confidence score
    - Verify LangFuse trace logged correctly
    - _Requirements: End-to-end KYC flow_
  
  - [ ]* 16.2 Write multi-agent orchestration test
    - Test: Natural language query requiring both KYC and Financial agents
    - Verify parallel agent invocation
    - Verify response synthesis combines results from both agents
    - Verify session memory maintained across turns
    - _Requirements: Multi-agent orchestration_
  
  - [ ]* 16.3 Write database failover test
    - Test: API request while NeonDB is unavailable
    - Verify graceful error response with HTTP 503
    - Verify retry logic executes correctly
    - Verify fallback to cached data when available
    - _Requirements: Database resilience_
  
  - [ ]* 16.4 Write rate limiting enforcement test
    - Test: Burst of requests exceeding rate limit
    - Verify requests beyond limit return HTTP 429
    - Verify rate limit resets after time window
    - Verify `Retry-After` header present
    - _Requirements: Rate limiting_
  
  - [ ]* 16.5 Write MCP server integration test
    - Test: Agent invocation requiring MCP tools
    - Verify MCP server responds correctly
    - Verify agent processes MCP response appropriately
    - _Requirements: MCP integration_
  
  - [ ]* 16.6 Write property tests for system-level invariants
    - **Property 7: Pincode-village relationship** - All villages returned for a pincode have that pincode in their record
    - **Validates: Data consistency**
    - Use Hypothesis to generate random valid pincodes from database
    - _Requirements: System-level correctness_

- [ ] 17. Documentation and deployment guides
  - [ ] 17.1 Create API documentation
    - Generate OpenAPI/Swagger documentation from FastAPI
    - Add endpoint descriptions, request/response examples
    - Document authentication and rate limiting
    - Add error code reference
    - _Requirements: API documentation_
  
  - [ ] 17.2 Create deployment guide
    - Document AWS Bedrock setup and credentials
    - Document NeonDB connection configuration
    - Document environment variable requirements
    - Add Docker deployment instructions
    - Add AgentCore deployment instructions
    - _Requirements: Deployment documentation_
  
  - [ ] 17.3 Create developer setup guide
    - Document local development environment setup
    - Add instructions for running tests
    - Document MCP server setup
    - Add troubleshooting guide
    - _Requirements: Developer documentation_
  
  - [ ] 17.4 Create README with architecture overview
    - Add system architecture diagram
    - Document key features and capabilities
    - Add quick start guide
    - Include links to detailed documentation
    - _Requirements: Project documentation_

- [ ] 18. Final checkpoint - Complete system verification
  - Ensure all tests pass, ask the user if questions arise.
  - Verify all components are integrated and functional
  - Verify documentation is complete and accurate

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation at major milestones
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- Integration tests validate end-to-end flows and component interactions
- The implementation follows a bottom-up approach: data layer → agents → API → frontend
- All agents use LangFuse for observability and trace logging
- Security is built-in: API key authentication, rate limiting, SQL injection prevention, TLS/SSL
- Performance optimizations: connection pooling, caching, parallel agent invocation
- Error handling is comprehensive: retries, fallbacks, graceful degradation
