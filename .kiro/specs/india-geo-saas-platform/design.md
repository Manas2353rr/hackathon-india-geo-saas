# Design Document: India Geo SaaS — Open Banking API Intelligence Platform

## Overview

The India Geo SaaS Platform is an Open Banking API Intelligence system designed to enable financial institutions to validate rural addresses for KYC compliance and assess financial inclusion metrics across India's districts and villages. The platform leverages a comprehensive database of 6+ lakh village records with geo-coordinates, combined with Amazon Bedrock's Claude models orchestrated through AWS Strands Agents SDK. The system provides three specialized AI agents: a KYC Address Validation Agent for RBI-compliant address resolution with fuzzy matching, a Financial Inclusion Scoring Agent for PMJDY coverage analysis and unbanked zone identification, and an Orchestrator Agent that routes natural language banking queries to appropriate sub-agents while maintaining session context.

The platform exposes RESTful APIs through FastAPI, integrates with NeonDB PostgreSQL via MCP servers, and provides comprehensive observability through LangFuse tracing. It supports both structured API calls for specific validation/scoring operations and natural language queries for complex banking intelligence workflows, making it suitable for bank branch expansion planning, loan origination systems, and regulatory compliance automation.

## Architecture


```mermaid
graph TB
    subgraph "Client Layer"
        WebDash[React Web Dashboard]
        APIClient[External API Clients]
    end
    
    subgraph "API Gateway Layer"
        FastAPI[FastAPI Backend<br/>Rate Limiting & Auth]
    end
    
    subgraph "Amazon Bedrock AgentCore"
        Orchestrator[Orchestrator Agent<br/>Claude Opus 4.7<br/>Session Memory]
        
        subgraph "Sub-Agents"
            KYCAgent[KYC Address<br/>Validation Agent<br/>Claude Sonnet 4.6]
            FinAgent[Financial Inclusion<br/>Scoring Agent<br/>Claude Sonnet 4.6]
        end
        
        Orchestrator -->|Routes Queries| KYCAgent
        Orchestrator -->|Routes Queries| FinAgent
    end
    
    subgraph "MCP Server Layer"
        StrandsMCP[Strands Agents MCP]
        AWSMCP[AWS Documentation MCP]
        AgentCoreMCP[AgentCore MCP]
        PostgresMCP[PostgreSQL MCP]
    end
    
    subgraph "Data Layer"
        NeonDB[(NeonDB PostgreSQL<br/>6+ Lakh Village Records)]
    end
    
    subgraph "Observability"
        LangFuse[LangFuse<br/>Agent Trace Logging]
    end
    
    WebDash --> FastAPI
    APIClient --> FastAPI
    
    FastAPI --> Orchestrator
    FastAPI --> KYCAgent
    FastAPI --> FinAgent
    
    KYCAgent --> PostgresMCP
    FinAgent --> PostgresMCP
    Orchestrator --> StrandsMCP
    Orchestrator --> AWSMCP
    Orchestrator --> AgentCoreMCP
    
    PostgresMCP --> NeonDB
    
    Orchestrator -.->|Traces| LangFuse
    KYCAgent -.->|Traces| LangFuse
    FinAgent -.->|Traces| LangFuse
    
    style Orchestrator fill:#ff9900
    style KYCAgent fill:#66b3ff
    style FinAgent fill:#66b3ff
    style NeonDB fill:#00cc66
    style LangFuse fill:#ffcc00
```

### System Flow

```mermaid
sequenceDiagram
    participant Client
    participant FastAPI
    participant Orchestrator
    participant KYCAgent
    participant FinAgent
    participant PostgresMCP
    participant NeonDB
    participant LangFuse
    
    Client->>FastAPI: POST /api/v1/query<br/>"Find unbanked villages in Rajasthan"
    FastAPI->>Orchestrator: Natural Language Query
    Orchestrator->>LangFuse: Log Query Start
    
    Orchestrator->>KYCAgent: Resolve Rajasthan villages
    KYCAgent->>PostgresMCP: Query villages table
    PostgresMCP->>NeonDB: SELECT * FROM villages<br/>WHERE state='Rajasthan'
    NeonDB-->>PostgresMCP: Village records
    PostgresMCP-->>KYCAgent: Geo data
    KYCAgent->>LangFuse: Log KYC trace
    KYCAgent-->>Orchestrator: Village list with confidence
    
    Orchestrator->>FinAgent: Score districts for inclusion
    FinAgent->>PostgresMCP: Query PMJDY coverage
    PostgresMCP->>NeonDB: Aggregate by district
    NeonDB-->>PostgresMCP: District metrics
    PostgresMCP-->>FinAgent: Coverage data
    FinAgent->>LangFuse: Log scoring trace
    FinAgent-->>Orchestrator: Inclusion scores
    
    Orchestrator->>LangFuse: Log Final Response
    Orchestrator-->>FastAPI: Synthesized response
    FastAPI-->>Client: JSON response with<br/>unbanked zones + scores
```

## Components and Interfaces

### Component 1: Orchestrator Agent

**Purpose**: Routes natural language banking queries to specialized sub-agents, maintains session memory, and synthesizes combined responses.

**Model**: Claude Opus 4.7 (anthropic.claude-opus-4-7)

**Interface**:
```python
interface OrchestratorAgent {
  processQuery(query: str, sessionId: str): OrchestratorResponse
  routeToKYCAgent(addressQuery: AddressQuery): KYCResponse
  routeToFinAgent(scoringQuery: ScoringQuery): FinancialScore
  synthesizeResponse(kycResult: KYCResponse, finResult: FinancialScore): str
  maintainSessionMemory(sessionId: str, context: dict): void
}
```

**Responsibilities**:
- Parse natural language banking queries
- Determine which sub-agents to invoke based on query intent
- Maintain conversation context across multi-turn interactions
- Synthesize responses from multiple agents into coherent answers
- Log all interactions to LangFuse for observability

**Tools Available**:
- KYC Address Validation Agent (as tool)
- Financial Inclusion Scoring Agent (as tool)
- Strands Agents MCP (best practices)
- AWS Documentation MCP (Bedrock/AgentCore docs)
- AgentCore MCP (deployment config)

### Component 2: KYC Address Validation Agent

**Purpose**: Validates and resolves Indian addresses for RBI-compliant KYC, handling spelling variations and returning confidence scores.

**Model**: Claude Sonnet 4.6 (anthropic.claude-sonnet-4-6)

**Interface**:
```python
interface KYCAddressAgent {
  validateAddress(address: AddressInput): ValidationResult
  resolvePincode(pincode: str): GeoHierarchy
  fuzzyMatchVillage(villageName: str, state: str): List[VillageMatch]
  getConfidenceScore(match: VillageMatch): float
  tagRBIZone(district: str): RBIZoneType
}
```

**Responsibilities**:
- Resolve pincode → village → district → sub-district → state hierarchy
- Handle spelling variations in village names using fuzzy matching algorithms
- Validate addresses against NeonDB village records
- Return confidence scores (0.0 to 1.0) for each address match
- Tag locations with RBI zone classifications (rural, semi-urban, urban, metro)

**Data Access**:
- PostgreSQL MCP connected to NeonDB
- Primary table: `villages`
- Fuzzy matching on `village_name` column

### Component 3: Financial Inclusion Scoring Agent

**Purpose**: Analyzes financial inclusion metrics for districts, identifies unbanked zones, and provides PMJDY coverage insights.

**Model**: Claude Sonnet 4.6 (anthropic.claude-sonnet-4-6)

**Interface**:
```python
interface FinancialInclusionAgent {
  scoreDistrict(district: str, state: str): InclusionScore
  identifyUnbankedZones(state: str, threshold: float): List[UnbankedZone]
  getPMJDYCoverage(district: str): PMJDYMetrics
  tagPrioritySectorLending(district: str): List[RBIFlag]
  rankDistrictsForExpansion(state: str): List[DistrictRanking]
}
```

**Responsibilities**:
- Calculate financial inclusion scores (0.0 to 1.0) for districts
- Identify unbanked and underbanked zones for bank expansion
- Analyze PMJDY (Pradhan Mantri Jan Dhan Yojana) coverage
- Tag regions with RBI priority sector lending flags
- Rank districts by expansion opportunity

**Scoring Factors**:
- Bank branch density per capita
- ATM availability
- PMJDY account penetration
- Distance to nearest banking facility
- Rural vs urban classification

### Component 4: FastAPI Backend

**Purpose**: Exposes RESTful API endpoints with authentication, rate limiting, and request routing to Bedrock agents.

**Interface**:
```python
interface FastAPIBackend {
  validateAddressEndpoint(request: AddressRequest): AddressResponse
  scoreDistrictEndpoint(request: ScoringRequest): ScoringResponse
  enrichVillageEndpoint(request: VillageRequest): VillageProfile
  resolvePincodeEndpoint(pincode: str): GeoHierarchy
  naturalLanguageQueryEndpoint(request: QueryRequest): QueryResponse
  healthCheckEndpoint(): HealthStatus
}
```

**Responsibilities**:
- Handle HTTP requests and responses
- Validate API keys and enforce rate limits
- Route requests to appropriate Bedrock agents
- Transform agent responses into API-compliant JSON
- Handle errors and return appropriate HTTP status codes
- Log requests for monitoring and debugging

**Middleware**:
- API key authentication
- Rate limiting (per-key quotas)
- CORS configuration
- Request/response logging
- Error handling and exception mapping

### Component 5: PostgreSQL MCP Server

**Purpose**: Provides secure, structured access to NeonDB PostgreSQL database for agent queries.

**Interface**:
```python
interface PostgreSQLMCP {
  queryVillages(filters: dict): List[VillageRecord]
  fuzzySearchVillage(name: str, state: str): List[VillageRecord]
  getVillageByPincode(pincode: str): List[VillageRecord]
  getDistrictMetrics(district: str, state: str): DistrictMetrics
  aggregateByState(state: str): StateMetrics
}
```

**Responsibilities**:
- Execute parameterized SQL queries against NeonDB
- Implement fuzzy matching for village name variations
- Aggregate data for district and state-level metrics
- Handle connection pooling and query optimization
- Sanitize inputs to prevent SQL injection

**Connection**:
- Environment variable: `NEON_DATABASE_URL`
- Connection pooling enabled
- Read-only access for agents (security)

## Data Models

### Model 1: VillageRecord

```python
interface VillageRecord {
  village_name: str
  pincode: str
  district: str
  sub_district: str
  state: str
  latitude: float
  longitude: float
  lg_code: str
  district_code: str
  state_code: str
}
```

**Validation Rules**:
- `village_name`: Non-empty string, max 200 characters
- `pincode`: 6-digit string matching Indian pincode format
- `latitude`: Float between 8.0 and 37.0 (India's latitude range)
- `longitude`: Float between 68.0 and 97.0 (India's longitude range)
- `state`: Must match one of India's 28 states or 8 union territories

**Indexes**:
- Primary key: `(village_name, pincode, district, state)`
- Index on `pincode` for fast lookups
- Index on `state` and `district` for aggregations
- Full-text search index on `village_name` for fuzzy matching

### Model 2: AddressInput

```python
interface AddressInput {
  village: str
  pincode: Optional[str]
  district: Optional[str]
  sub_district: Optional[str]
  state: str
}
```

**Validation Rules**:
- `village`: Required, non-empty string
- `state`: Required, must be valid Indian state/UT
- `pincode`: Optional, if provided must be 6-digit string
- At least one of `pincode`, `district`, or `sub_district` must be provided

### Model 3: ValidationResult

```python
interface ValidationResult {
  isValid: bool
  confidence: float
  matchedVillage: VillageRecord
  alternativeMatches: List[VillageMatch]
  rbiZone: RBIZoneType
  validationErrors: List[str]
}
```

**Validation Rules**:
- `confidence`: Float between 0.0 and 1.0
- `isValid`: True if confidence >= 0.7
- `alternativeMatches`: Max 5 alternatives, sorted by confidence descending
- `rbiZone`: Enum of ["rural", "semi-urban", "urban", "metro"]

### Model 4: InclusionScore

```python
interface InclusionScore {
  district: str
  state: str
  score: float
  pmjdyCoverage: float
  branchDensity: float
  atmDensity: float
  unbankedPopulationEstimate: int
  prioritySectorFlags: List[RBIFlag]
  recommendedForExpansion: bool
}
```

**Validation Rules**:
- `score`: Float between 0.0 and 1.0 (composite inclusion score)
- `pmjdyCoverage`: Float between 0.0 and 1.0 (percentage as decimal)
- `branchDensity`: Float >= 0.0 (branches per 100k population)
- `atmDensity`: Float >= 0.0 (ATMs per 100k population)
- `unbankedPopulationEstimate`: Integer >= 0
- `recommendedForExpansion`: True if score < 0.5

### Model 5: GeoHierarchy

```python
interface GeoHierarchy {
  pincode: str
  villages: List[str]
  sub_district: str
  district: str
  state: str
  coordinates: List[GeoCoordinate]
}
```

**Validation Rules**:
- `pincode`: 6-digit string
- `villages`: Non-empty list of village names
- `coordinates`: List of (latitude, longitude) tuples for all villages in pincode

### Model 6: QueryRequest

```python
interface QueryRequest {
  query: str
  sessionId: Optional[str]
  context: Optional[dict]
}
```

**Validation Rules**:
- `query`: Required, non-empty string, max 1000 characters
- `sessionId`: Optional UUID for multi-turn conversations
- `context`: Optional dictionary for additional query parameters

### Model 7: OrchestratorResponse

```python
interface OrchestratorResponse {
  answer: str
  agentsInvoked: List[str]
  kycResults: Optional[List[ValidationResult]]
  financialScores: Optional[List[InclusionScore]]
  sessionId: str
  traceId: str
}
```

**Validation Rules**:
- `answer`: Non-empty string with synthesized response
- `agentsInvoked`: List of agent names that were called
- `sessionId`: UUID for session tracking
- `traceId`: UUID for LangFuse trace correlation

## Error Handling

### Error Scenario 1: Invalid Pincode

**Condition**: User provides pincode that doesn't exist in database or is malformed
**Response**: Return HTTP 400 with error message "Invalid pincode format or pincode not found in database"
**Recovery**: Suggest fuzzy matching on village name instead, or return list of valid pincodes in the specified state

### Error Scenario 2: Fuzzy Match Ambiguity

**Condition**: Village name fuzzy matching returns multiple high-confidence matches (>0.7)
**Response**: Return HTTP 200 with `isValid=false` and populate `alternativeMatches` with all candidates
**Recovery**: Client must disambiguate by providing additional context (district, pincode, or sub-district)

### Error Scenario 3: NeonDB Connection Failure

**Condition**: PostgreSQL MCP cannot connect to NeonDB or query times out
**Response**: Return HTTP 503 with error message "Database temporarily unavailable"
**Recovery**: Implement exponential backoff retry (3 attempts), fallback to cached data if available, alert monitoring system

### Error Scenario 4: Bedrock Agent Timeout

**Condition**: Agent invocation exceeds 30-second timeout
**Response**: Return HTTP 504 with error message "Agent processing timeout"
**Recovery**: Log timeout to LangFuse, return partial results if available, suggest breaking query into smaller requests

### Error Scenario 5: Rate Limit Exceeded

**Condition**: API key exceeds configured rate limit (e.g., 100 requests/minute)
**Response**: Return HTTP 429 with `Retry-After` header indicating seconds until reset
**Recovery**: Client implements exponential backoff, FastAPI tracks rate limit windows per API key

### Error Scenario 6: Invalid API Key

**Condition**: Request contains missing, malformed, or revoked API key
**Response**: Return HTTP 401 with error message "Invalid or missing API key"
**Recovery**: Client must obtain valid API key, no retry logic needed

### Error Scenario 7: Agent Hallucination Detection

**Condition**: Agent response contains data not present in database or contradicts known facts
**Response**: Log warning to LangFuse, return HTTP 200 with low confidence score and warning flag
**Recovery**: Implement validation layer that cross-checks agent responses against database, flag responses with `confidence < 0.5` as "requires verification"

## Testing Strategy

### Unit Testing Approach

**Framework**: pytest for Python components

**Key Test Cases**:
1. **Address Validation Logic**
   - Test valid address resolution with exact matches
   - Test fuzzy matching with common spelling variations
   - Test confidence score calculation accuracy
   - Test RBI zone classification logic

2. **Financial Scoring Algorithms**
   - Test inclusion score calculation with known district data
   - Test PMJDY coverage computation
   - Test unbanked zone identification thresholds
   - Test district ranking algorithms

3. **API Endpoint Validation**
   - Test request validation and error responses
   - Test authentication and rate limiting
   - Test response format compliance
   - Test error handling for edge cases

4. **Database Query Logic**
   - Test SQL query generation and parameterization
   - Test fuzzy search algorithm accuracy
   - Test aggregation queries for metrics
   - Test connection pooling and timeout handling

**Coverage Goals**: 80% code coverage for core business logic, 90% for API endpoints

### Property-Based Testing Approach

**Property Test Library**: Hypothesis (Python)

**Properties to Test**:

1. **Address Resolution Idempotency**
   - Property: Resolving the same address multiple times returns identical results
   - Generator: Random valid addresses from database

2. **Confidence Score Bounds**
   - Property: All confidence scores are between 0.0 and 1.0
   - Generator: Random address inputs (valid and invalid)

3. **Fuzzy Match Consistency**
   - Property: Fuzzy matching with higher edit distance returns lower confidence
   - Generator: Village names with controlled character mutations

4. **Inclusion Score Monotonicity**
   - Property: Districts with more bank branches have higher inclusion scores
   - Generator: Synthetic district data with varying branch counts

5. **Pincode-Village Relationship**
   - Property: All villages returned for a pincode have that pincode in their record
   - Generator: Random valid pincodes from database

6. **API Response Schema Compliance**
   - Property: All API responses match OpenAPI schema
   - Generator: Random valid API requests

### Integration Testing Approach

**Framework**: pytest with Docker Compose for service orchestration

**Integration Test Scenarios**:

1. **End-to-End Address Validation Flow**
   - Start: API request with address
   - Path: FastAPI → Orchestrator → KYC Agent → PostgreSQL MCP → NeonDB
   - Verify: Response contains valid VillageRecord with confidence score
   - Verify: LangFuse trace logged correctly

2. **Multi-Agent Orchestration**
   - Start: Natural language query requiring both KYC and Financial agents
   - Path: FastAPI → Orchestrator → (KYC Agent + Financial Agent in parallel) → Synthesize
   - Verify: Response combines results from both agents
   - Verify: Session memory maintained across turns

3. **Database Failover Handling**
   - Start: API request while NeonDB is unavailable
   - Path: FastAPI → Agent → PostgreSQL MCP → Connection failure
   - Verify: Graceful error response with HTTP 503
   - Verify: Retry logic executes correctly

4. **Rate Limiting Enforcement**
   - Start: Burst of requests exceeding rate limit
   - Path: FastAPI rate limiter middleware
   - Verify: Requests beyond limit return HTTP 429
   - Verify: Rate limit resets after time window

5. **MCP Server Integration**
   - Start: Agent invocation requiring MCP tools
   - Path: Agent → MCP Server → External resource
   - Verify: MCP server responds correctly
   - Verify: Agent processes MCP response appropriately

**Test Environment**:
- Docker Compose with FastAPI, NeonDB (test instance), and mock Bedrock agents
- Separate test database with subset of village records
- Mock LangFuse endpoint for trace validation

## Performance Considerations

### Latency Requirements

- **Address Validation API**: < 500ms p95 latency
- **Financial Scoring API**: < 1000ms p95 latency
- **Natural Language Query API**: < 3000ms p95 latency (multi-agent orchestration)
- **Pincode Resolution API**: < 200ms p95 latency (simple database lookup)

### Optimization Strategies

1. **Database Query Optimization**
   - Implement connection pooling (min 5, max 20 connections)
   - Use prepared statements for common queries
   - Add indexes on frequently queried columns (pincode, state, district)
   - Implement full-text search index for village name fuzzy matching
   - Cache frequently accessed district metrics (TTL: 1 hour)

2. **Agent Invocation Optimization**
   - Parallel invocation of KYC and Financial agents when both needed
   - Implement request batching for bulk address validation
   - Use Bedrock's streaming API for long-running queries
   - Set appropriate timeout values (30s for agents, 10s for database)

3. **Caching Strategy**
   - Redis cache for pincode → geo hierarchy mappings (TTL: 24 hours)
   - In-memory cache for RBI zone classifications (static data)
   - Cache district inclusion scores (TTL: 6 hours, updated nightly)
   - Cache fuzzy match results for common village name variations

4. **Rate Limiting Configuration**
   - Default: 100 requests/minute per API key
   - Premium tier: 1000 requests/minute per API key
   - Burst allowance: 20 requests in 1 second
   - Implement token bucket algorithm for smooth rate limiting

### Scalability Targets

- **Concurrent Users**: Support 1000 concurrent API requests
- **Database Size**: Optimize for 10M+ village records (current: 600k)
- **Agent Throughput**: 50 agent invocations per second per agent type
- **Session Memory**: Support 10k active sessions with 30-minute TTL

## Security Considerations

### Authentication and Authorization

- **API Key Management**: Generate cryptographically secure API keys (256-bit)
- **Key Rotation**: Support key rotation without service interruption
- **Role-Based Access**: Implement tiers (basic, premium, enterprise) with different rate limits
- **Key Storage**: Store API keys hashed (bcrypt) in secure database

### Data Security

- **Database Encryption**: Enable encryption at rest for NeonDB
- **TLS/SSL**: Enforce HTTPS for all API endpoints (TLS 1.3)
- **Connection Security**: Use SSL for NeonDB connections
- **Secrets Management**: Store credentials in AWS Secrets Manager, not environment variables

### Input Validation and Sanitization

- **SQL Injection Prevention**: Use parameterized queries exclusively
- **XSS Prevention**: Sanitize all user inputs before processing
- **Request Size Limits**: Max 10KB per API request body
- **Query Complexity Limits**: Limit natural language query length to 1000 characters

### Agent Security

- **Prompt Injection Protection**: Validate and sanitize user queries before agent invocation
- **Output Validation**: Verify agent responses against database facts
- **Hallucination Detection**: Flag low-confidence responses for manual review
- **Agent Isolation**: Run agents in isolated Bedrock environments

### Compliance

- **RBI KYC Guidelines**: Ensure address validation meets RBI KYC norms
- **Data Privacy**: No PII storage beyond session memory (30-minute TTL)
- **Audit Logging**: Log all API requests with timestamps and API keys
- **GDPR Compliance**: Implement data deletion APIs for user requests

### Monitoring and Alerting

- **Anomaly Detection**: Alert on unusual query patterns or spike in errors
- **Failed Authentication Tracking**: Alert on repeated failed API key attempts
- **Database Access Monitoring**: Log all database queries for audit trail
- **Agent Behavior Monitoring**: Track agent response patterns for drift detection

## Dependencies

### Core Infrastructure

- **Amazon Bedrock**: Claude Opus 4.7 and Claude Sonnet 4.6 models
- **AWS Strands Agents SDK**: Agent development framework
- **Amazon Bedrock AgentCore**: Agent deployment and runtime
- **NeonDB PostgreSQL**: Primary database (6+ lakh village records)

### Backend Framework

- **FastAPI**: Python web framework for REST APIs
- **Uvicorn**: ASGI server for FastAPI
- **Pydantic**: Data validation and settings management
- **SQLAlchemy**: Database ORM and query builder

### MCP Servers

- **Strands Agents MCP**: Agent development best practices
- **AWS Documentation MCP**: Up-to-date Bedrock and AgentCore documentation
- **AgentCore MCP**: Deployment configuration and management
- **PostgreSQL MCP**: Database access for agents

### Observability

- **LangFuse**: Agent trace logging and observability
- **Prometheus**: Metrics collection (optional)
- **Grafana**: Metrics visualization (optional)

### Development and Deployment

- **Docker**: Containerization for AgentCore deployment
- **Poetry** or **pip**: Python dependency management
- **pytest**: Testing framework
- **Hypothesis**: Property-based testing library
- **Black**: Code formatting
- **Ruff**: Linting and code quality

### External Libraries

- **python-dotenv**: Environment variable management
- **httpx**: Async HTTP client for API calls
- **redis**: Caching layer (optional)
- **boto3**: AWS SDK for Bedrock and Secrets Manager
- **fuzzywuzzy** or **rapidfuzz**: Fuzzy string matching for village names
- **geopy**: Geospatial calculations (distance, coordinates)

### Frontend (React Dashboard)

- **React**: UI framework
- **TypeScript**: Type-safe JavaScript
- **Axios**: HTTP client for API calls
- **React Query**: Data fetching and caching
- **Tailwind CSS**: Styling framework
- **Recharts**: Data visualization for inclusion scores

### Version Requirements

- Python: >= 3.11
- FastAPI: >= 0.110.0
- SQLAlchemy: >= 2.0
- boto3: >= 1.34.0
- Node.js: >= 20.x (for React dashboard)
- Docker: >= 24.0
- PostgreSQL: >= 15.0 (NeonDB)

### AWS Services

- **Amazon Bedrock**: Model inference
- **AWS Secrets Manager**: Credential storage
- **Amazon CloudWatch**: Logging and monitoring (optional)
- **AWS Lambda**: Serverless deployment option (alternative to AgentCore)
- **Amazon API Gateway**: API management (optional)
