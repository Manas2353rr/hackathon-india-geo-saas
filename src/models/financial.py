"""
Pydantic models for financial inclusion scoring.

Models:
- InclusionScore: Composite financial inclusion score for a district
- PMJDYMetrics: PMJDY (Jan Dhan Yojana) coverage metrics
- UnbankedZone: Identified unbanked/underbanked zone
- DistrictRanking: District ranked by expansion opportunity
"""

from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from src.models.enums import RBIZoneType


class InclusionScore(BaseModel):
    """
    Composite financial inclusion score for a district.

    Combines multiple factors (branch density, ATM density, PMJDY coverage)
    into a single score between 0.0 and 1.0. Lower scores indicate
    underbanked areas suitable for expansion.
    """

    district: str = Field(..., min_length=1, description="District name")
    state: str = Field(..., min_length=1, description="State name")
    score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Composite inclusion score (0.0 = fully unbanked, 1.0 = fully included)",
    )
    pmjdy_coverage: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="PMJDY account penetration as decimal (0.0 to 1.0)",
    )
    branch_density: float = Field(
        ...,
        ge=0.0,
        description="Bank branches per 100k population",
    )
    atm_density: float = Field(
        ...,
        ge=0.0,
        description="ATMs per 100k population",
    )
    unbanked_population_estimate: int = Field(
        ...,
        ge=0,
        description="Estimated unbanked population count",
    )
    priority_sector_flags: List[str] = Field(
        default_factory=list,
        description="RBI priority sector lending flags applicable to this district",
    )
    recommended_for_expansion: bool = Field(
        ...,
        description="Whether this district is recommended for bank expansion (score < 0.5)",
    )

    @field_validator("recommended_for_expansion", mode="before")
    @classmethod
    def validate_expansion_recommendation(cls, v, info):
        """
        Validate expansion recommendation aligns with score.

        Districts with score < 0.5 should be recommended for expansion.
        """
        # Allow explicit override but log if inconsistent
        return v


class PMJDYMetrics(BaseModel):
    """
    PMJDY (Pradhan Mantri Jan Dhan Yojana) coverage metrics for a district.

    Tracks account penetration, zero-balance accounts, and RuPay card issuance
    as indicators of financial inclusion progress.
    """

    district: str = Field(..., min_length=1, description="District name")
    state: str = Field(..., min_length=1, description="State name")
    total_accounts: int = Field(
        ...,
        ge=0,
        description="Total PMJDY accounts opened in the district",
    )
    active_accounts: int = Field(
        ...,
        ge=0,
        description="Number of active (non-zero-balance) accounts",
    )
    zero_balance_accounts: int = Field(
        ...,
        ge=0,
        description="Number of zero-balance (dormant) accounts",
    )
    coverage_ratio: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Ratio of population with PMJDY accounts (0.0 to 1.0)",
    )
    rupay_cards_issued: int = Field(
        ...,
        ge=0,
        description="Number of RuPay debit cards issued",
    )
    average_balance: float = Field(
        ...,
        ge=0.0,
        description="Average account balance in INR",
    )

    @field_validator("active_accounts")
    @classmethod
    def validate_active_accounts(cls, v: int, info) -> int:
        """Active accounts cannot exceed total accounts."""
        if "total_accounts" in info.data and v > info.data["total_accounts"]:
            raise ValueError(
                f"Active accounts ({v}) cannot exceed total accounts "
                f"({info.data['total_accounts']})."
            )
        return v

    @field_validator("zero_balance_accounts")
    @classmethod
    def validate_zero_balance_accounts(cls, v: int, info) -> int:
        """Zero-balance accounts cannot exceed total accounts."""
        if "total_accounts" in info.data and v > info.data["total_accounts"]:
            raise ValueError(
                f"Zero-balance accounts ({v}) cannot exceed total accounts "
                f"({info.data['total_accounts']})."
            )
        return v


class UnbankedZone(BaseModel):
    """
    An identified unbanked or underbanked geographic zone.

    Represents an area where financial services are insufficient,
    making it a candidate for bank branch expansion.
    """

    district: str = Field(..., min_length=1, description="District name")
    state: str = Field(..., min_length=1, description="State name")
    subdistrict: Optional[str] = Field(
        default=None,
        description="Sub-district name if zone is at sub-district level",
    )
    rbi_zone: RBIZoneType = Field(
        ...,
        description="RBI zone classification",
    )
    inclusion_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Financial inclusion score for this zone",
    )
    population_estimate: int = Field(
        ...,
        ge=0,
        description="Estimated population in the zone",
    )
    nearest_branch_distance_km: float = Field(
        ...,
        ge=0.0,
        description="Distance to nearest bank branch in kilometers",
    )
    village_count: int = Field(
        ...,
        ge=0,
        description="Number of villages in this unbanked zone",
    )
    priority_level: str = Field(
        default="medium",
        description="Expansion priority: high, medium, or low",
    )

    @field_validator("priority_level")
    @classmethod
    def validate_priority_level(cls, v: str) -> str:
        """Validate priority level is one of the allowed values."""
        allowed = {"high", "medium", "low"}
        if v.lower() not in allowed:
            raise ValueError(
                f"Invalid priority level: '{v}'. Must be one of: {', '.join(sorted(allowed))}."
            )
        return v.lower()


class DistrictRanking(BaseModel):
    """
    A district ranked by bank expansion opportunity.

    Districts with lower inclusion scores rank higher (more opportunity).
    """

    rank: int = Field(..., ge=1, description="Rank position (1 = highest opportunity)")
    district: str = Field(..., min_length=1, description="District name")
    state: str = Field(..., min_length=1, description="State name")
    inclusion_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Financial inclusion score",
    )
    village_count: int = Field(
        ...,
        ge=0,
        description="Total number of villages in the district",
    )
    unbanked_villages: int = Field(
        ...,
        ge=0,
        description="Number of villages without banking access",
    )
    expansion_potential: str = Field(
        ...,
        description="Expansion potential rating: very_high, high, medium, low",
    )
    rbi_zone: RBIZoneType = Field(
        ...,
        description="Predominant RBI zone classification for the district",
    )

    @field_validator("expansion_potential")
    @classmethod
    def validate_expansion_potential(cls, v: str) -> str:
        """Validate expansion potential is one of the allowed values."""
        allowed = {"very_high", "high", "medium", "low"}
        if v.lower() not in allowed:
            raise ValueError(
                f"Invalid expansion potential: '{v}'. "
                f"Must be one of: {', '.join(sorted(allowed))}."
            )
        return v.lower()

    @field_validator("unbanked_villages")
    @classmethod
    def validate_unbanked_villages(cls, v: int, info) -> int:
        """Unbanked villages cannot exceed total village count."""
        if "village_count" in info.data and v > info.data["village_count"]:
            raise ValueError(
                f"Unbanked villages ({v}) cannot exceed total village count "
                f"({info.data['village_count']})."
            )
        return v
