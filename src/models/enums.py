"""
Shared enumerations for the India Geo SaaS Platform.

Enums:
- RBIZoneType: RBI zone classification for geographic areas
- PriorityLevel: Expansion priority levels
- ExpansionPotential: District expansion potential ratings
- HealthStatus: System health status values
"""

from enum import Enum


class RBIZoneType(str, Enum):
    """
    RBI zone classification for geographic areas.

    Based on RBI's classification of centers for banking regulation:
    - rural: Population < 10,000
    - semi_urban: Population 10,000 - 100,000
    - urban: Population 100,000 - 1,000,000
    - metro: Population > 1,000,000
    """

    rural = "rural"
    semi_urban = "semi-urban"
    urban = "urban"
    metro = "metro"


class PriorityLevel(str, Enum):
    """Priority level for bank expansion zones."""

    high = "high"
    medium = "medium"
    low = "low"


class ExpansionPotential(str, Enum):
    """Expansion potential rating for districts."""

    very_high = "very_high"
    high = "high"
    medium = "medium"
    low = "low"


class HealthStatus(str, Enum):
    """System health status values."""

    healthy = "healthy"
    unhealthy = "unhealthy"
    degraded = "degraded"
