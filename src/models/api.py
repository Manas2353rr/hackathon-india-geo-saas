"""
Pydantic models for API request/response contracts.

Models:
- QueryRequest: Natural language query input
- OrchestratorResponse: Multi-agent orchestrated response
- AddressRequest: KYC address validation request
- AddressResponse: KYC address validation response
- ScoringRequest: Financial inclusion scoring request
- ScoringResponse: Financial inclusion scoring response
- HealthResponse: Health check endpoint response
- ErrorResponse: Standardized error response
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.models.address import ValidationResult
from src.models.financial import DistrictRanking, InclusionScore, UnbankedZone


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    """
    Natural language query request for the orchestrator agent.

    Supports multi-turn conversations via session IDs and optional
    context for additional query parameters.
    """

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Natural language banking query (max 1000 characters)",
        json_schema_extra={"example": "Find unbanked villages in Rajasthan with low PMJDY coverage"},
    )
    session_id: Optional[str] = Field(
        default=None,
        description="UUID session ID for multi-turn conversations",
        json_schema_extra={"example": "550e8400-e29b-41d4-a716-446655440000"},
    )
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context parameters for the query",
    )

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate session_id is a valid UUID format when provided."""
        if v is not None:
            try:
                UUID(v)
            except ValueError:
                raise ValueError(
                    f"Invalid session_id format: '{v}'. Must be a valid UUID."
                )
        return v

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        """Validate query is not just whitespace."""
        if not v.strip():
            raise ValueError("Query cannot be empty or whitespace only.")
        return v.strip()


class AddressRequest(BaseModel):
    """
    Request model for the KYC address validation endpoint.

    Wraps AddressInput with optional parameters for controlling
    the validation behavior.
    """

    village: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Village or area name to validate",
        json_schema_extra={"example": "Pangi"},
    )
    pincode: Optional[str] = Field(
        default=None,
        description="6-digit Indian postal code",
        json_schema_extra={"example": "176323"},
    )
    district: Optional[str] = Field(
        default=None,
        max_length=100,
        description="District name",
        json_schema_extra={"example": "Chamba"},
    )
    subdistrict: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Sub-district / tehsil name",
    )
    state: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Indian state or union territory name",
        json_schema_extra={"example": "Himachal Pradesh"},
    )
    fuzzy_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Minimum fuzzy match threshold (0.0 to 1.0)",
    )
    max_alternatives: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of alternative matches to return",
    )

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: Optional[str]) -> Optional[str]:
        """Validate pincode is a 6-digit string when provided."""
        if v is not None:
            import re
            if not re.match(r"^\d{6}$", v):
                raise ValueError(
                    f"Invalid pincode format: '{v}'. Must be a 6-digit numeric string."
                )
        return v


class ScoringRequest(BaseModel):
    """
    Request model for the financial inclusion scoring endpoint.

    Specifies the district and state to score, with optional
    parameters for controlling the analysis.
    """

    district: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="District name to score",
        json_schema_extra={"example": "Chamba"},
    )
    state: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="State name",
        json_schema_extra={"example": "Himachal Pradesh"},
    )
    include_pmjdy: bool = Field(
        default=True,
        description="Whether to include PMJDY metrics in the response",
    )
    include_unbanked_zones: bool = Field(
        default=True,
        description="Whether to identify unbanked zones",
    )
    unbanked_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Inclusion score threshold below which a zone is considered unbanked",
    )


# ---------------------------------------------------------------------------
# Response Models
# ---------------------------------------------------------------------------


class OrchestratorResponse(BaseModel):
    """
    Response from the orchestrator agent after processing a natural language query.

    Contains the synthesized answer, details of which agents were invoked,
    and optional structured results from sub-agents.
    """

    answer: str = Field(
        ...,
        min_length=1,
        description="Synthesized natural language response",
    )
    agents_invoked: List[str] = Field(
        default_factory=list,
        description="List of agent names that were called to produce this response",
        json_schema_extra={"example": ["kyc_address_agent", "financial_inclusion_agent"]},
    )
    kyc_results: Optional[List[ValidationResult]] = Field(
        default=None,
        description="Structured KYC validation results, if KYC agent was invoked",
    )
    financial_scores: Optional[List[InclusionScore]] = Field(
        default=None,
        description="Structured financial inclusion scores, if scoring agent was invoked",
    )
    session_id: str = Field(
        ...,
        description="Session UUID for conversation continuity",
    )
    trace_id: str = Field(
        ...,
        description="LangFuse trace UUID for observability correlation",
    )

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, v: str) -> str:
        """Validate session_id is a valid UUID."""
        try:
            UUID(v)
        except ValueError:
            raise ValueError(f"Invalid session_id format: '{v}'. Must be a valid UUID.")
        return v

    @field_validator("trace_id")
    @classmethod
    def validate_trace_id(cls, v: str) -> str:
        """Validate trace_id is a valid UUID."""
        try:
            UUID(v)
        except ValueError:
            raise ValueError(f"Invalid trace_id format: '{v}'. Must be a valid UUID.")
        return v


class AddressResponse(BaseModel):
    """
    Response from the KYC address validation endpoint.

    Wraps ValidationResult with additional metadata.
    """

    success: bool = Field(..., description="Whether the request was processed successfully")
    result: Optional[ValidationResult] = Field(
        default=None,
        description="Validation result with confidence score and matches",
    )
    processing_time_ms: float = Field(
        ...,
        ge=0.0,
        description="Request processing time in milliseconds",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="LangFuse trace UUID for observability",
    )


class ScoringResponse(BaseModel):
    """
    Response from the financial inclusion scoring endpoint.

    Contains the inclusion score, optional PMJDY metrics,
    and identified unbanked zones.
    """

    success: bool = Field(..., description="Whether the request was processed successfully")
    inclusion_score: Optional[InclusionScore] = Field(
        default=None,
        description="Composite financial inclusion score for the district",
    )
    unbanked_zones: Optional[List[UnbankedZone]] = Field(
        default=None,
        description="Identified unbanked zones within the district",
    )
    district_rankings: Optional[List[DistrictRanking]] = Field(
        default=None,
        description="District rankings for expansion opportunity",
    )
    processing_time_ms: float = Field(
        ...,
        ge=0.0,
        description="Request processing time in milliseconds",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="LangFuse trace UUID for observability",
    )


class HealthResponse(BaseModel):
    """
    Response from the health check endpoint.

    Reports the overall system health and individual component statuses.
    """

    status: str = Field(
        ...,
        description="Overall health status: 'healthy' or 'unhealthy'",
        json_schema_extra={"example": "healthy"},
    )
    database_connected: bool = Field(
        ...,
        description="Whether the database connection is active",
    )
    agents_available: bool = Field(
        default=False,
        description="Whether Bedrock agents are reachable",
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Health check timestamp (UTC)",
    )
    version: str = Field(
        default="0.1.0",
        description="Application version",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Validate status is one of the allowed values."""
        allowed = {"healthy", "unhealthy", "degraded"}
        if v.lower() not in allowed:
            raise ValueError(
                f"Invalid status: '{v}'. Must be one of: {', '.join(sorted(allowed))}."
            )
        return v.lower()


class ErrorResponse(BaseModel):
    """
    Standardized error response for API errors.

    Provides consistent error formatting across all endpoints.
    """

    error: str = Field(..., description="Error type or code")
    message: str = Field(..., description="Human-readable error message")
    detail: Optional[str] = Field(
        default=None,
        description="Additional error details for debugging",
    )
    status_code: int = Field(
        ...,
        ge=400,
        le=599,
        description="HTTP status code",
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Error timestamp (UTC)",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="Trace ID for error correlation",
    )
