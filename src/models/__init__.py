"""
Pydantic data models for the India Geo SaaS Platform.

This package provides validated data models for:
- Shared enumerations (enums.py)
- Address validation and geo-hierarchy (address.py)
- Financial inclusion scoring (financial.py)
- API request/response contracts (api.py)
"""

from src.models.enums import (
    ExpansionPotential,
    HealthStatus,
    PriorityLevel,
    RBIZoneType,
)
from src.models.address import AddressInput, GeoHierarchy, ValidationResult, VillageMatch
from src.models.financial import (
    DistrictRanking,
    InclusionScore,
    PMJDYMetrics,
    UnbankedZone,
)
from src.models.api import (
    AddressRequest,
    AddressResponse,
    ErrorResponse,
    HealthResponse,
    OrchestratorResponse,
    QueryRequest,
    ScoringRequest,
    ScoringResponse,
)

__all__ = [
    # Enums
    "RBIZoneType",
    "PriorityLevel",
    "ExpansionPotential",
    "HealthStatus",
    # Address models
    "AddressInput",
    "ValidationResult",
    "VillageMatch",
    "GeoHierarchy",
    # Financial models
    "InclusionScore",
    "PMJDYMetrics",
    "UnbankedZone",
    "DistrictRanking",
    # API models
    "QueryRequest",
    "OrchestratorResponse",
    "AddressRequest",
    "AddressResponse",
    "ScoringRequest",
    "ScoringResponse",
    "HealthResponse",
    "ErrorResponse",
]
