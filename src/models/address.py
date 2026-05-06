"""
Pydantic models for address validation and geographic hierarchy.

Models:
- AddressInput: Input for KYC address validation
- ValidationResult: Result of address validation with confidence scoring
- VillageMatch: A single fuzzy-matched village candidate
- GeoHierarchy: Full geographic hierarchy for a pincode/village
"""

import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from src.models.enums import RBIZoneType


# Valid Indian states and union territories
INDIAN_STATES_AND_UTS = frozenset([
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    # Union Territories
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
])

PINCODE_PATTERN = re.compile(r"^\d{6}$")

# India geographic bounds
LATITUDE_MIN = 8.0
LATITUDE_MAX = 37.0
LONGITUDE_MIN = 68.0
LONGITUDE_MAX = 97.0


class AddressInput(BaseModel):
    """
    Input model for KYC address validation.

    Requires at minimum a village/area name and state. At least one of
    pincode, district, or subdistrict must also be provided for disambiguation.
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
        json_schema_extra={"example": "Pangi"},
    )
    state: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Indian state or union territory name",
        json_schema_extra={"example": "Himachal Pradesh"},
    )

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: Optional[str]) -> Optional[str]:
        """Validate pincode is a 6-digit string when provided."""
        if v is not None and not PINCODE_PATTERN.match(v):
            raise ValueError(
                f"Invalid pincode format: '{v}'. Must be a 6-digit numeric string."
            )
        return v

    @field_validator("state")
    @classmethod
    def validate_state(cls, v: str) -> str:
        """Validate state is a recognized Indian state or union territory."""
        if v.strip() not in INDIAN_STATES_AND_UTS:
            raise ValueError(
                f"Invalid state: '{v}'. Must be a valid Indian state or union territory."
            )
        return v.strip()

    @field_validator("village")
    @classmethod
    def validate_village(cls, v: str) -> str:
        """Validate village name is non-empty after stripping."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("Village name cannot be empty or whitespace only.")
        return stripped

    @model_validator(mode="after")
    def validate_disambiguation(self) -> "AddressInput":
        """Ensure at least one of pincode, district, or subdistrict is provided."""
        if not any([self.pincode, self.district, self.subdistrict]):
            raise ValueError(
                "At least one of 'pincode', 'district', or 'subdistrict' must be provided "
                "for address disambiguation."
            )
        return self


class VillageMatch(BaseModel):
    """
    A single village match result from fuzzy matching.

    Represents a candidate match with its confidence score and
    full geographic details from the database.
    """

    village_code: str = Field(..., description="Unique village code from census data")
    area_name: str = Field(..., description="Matched village/area name")
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Match confidence score (0.0 to 1.0)",
    )
    state_code: str = Field(..., description="State code")
    state_name: str = Field(..., description="State name")
    district_code: str = Field(..., description="District code")
    district_name: str = Field(..., description="District name")
    subdistrict_code: str = Field(..., description="Sub-district code")
    subdistrict_name: str = Field(..., description="Sub-district name")
    pincode: Optional[str] = Field(default=None, description="6-digit pincode if available")
    latitude: Optional[float] = Field(default=None, description="Geographic latitude")
    longitude: Optional[float] = Field(default=None, description="Geographic longitude")

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: Optional[str]) -> Optional[str]:
        """Validate pincode format when provided."""
        if v is not None and not PINCODE_PATTERN.match(v):
            raise ValueError(f"Invalid pincode format: '{v}'. Must be a 6-digit string.")
        return v

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, v: Optional[float]) -> Optional[float]:
        """Validate latitude is within India's range."""
        if v is not None and not (LATITUDE_MIN <= v <= LATITUDE_MAX):
            raise ValueError(
                f"Invalid latitude: {v}. Must be between {LATITUDE_MIN} and {LATITUDE_MAX}."
            )
        return v

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, v: Optional[float]) -> Optional[float]:
        """Validate longitude is within India's range."""
        if v is not None and not (LONGITUDE_MIN <= v <= LONGITUDE_MAX):
            raise ValueError(
                f"Invalid longitude: {v}. Must be between {LONGITUDE_MIN} and {LONGITUDE_MAX}."
            )
        return v


class ValidationResult(BaseModel):
    """
    Result of KYC address validation.

    Contains the validation outcome, confidence score, matched village,
    alternative candidates, RBI zone classification, and any validation errors.
    """

    is_valid: bool = Field(
        ...,
        description="Whether the address is considered valid (confidence >= 0.7)",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Overall validation confidence score (0.0 to 1.0)",
    )
    matched_village: Optional[VillageMatch] = Field(
        default=None,
        description="Best matching village record, if found",
    )
    alternative_matches: List[VillageMatch] = Field(
        default_factory=list,
        max_length=5,
        description="Up to 5 alternative matches sorted by confidence descending",
    )
    rbi_zone: Optional[RBIZoneType] = Field(
        default=None,
        description="RBI zone classification for the matched location",
    )
    validation_errors: List[str] = Field(
        default_factory=list,
        description="List of validation error messages",
    )

    @field_validator("alternative_matches")
    @classmethod
    def validate_alternatives_sorted(cls, v: List[VillageMatch]) -> List[VillageMatch]:
        """Ensure alternative matches are sorted by confidence descending."""
        if len(v) > 1:
            for i in range(len(v) - 1):
                if v[i].confidence < v[i + 1].confidence:
                    # Sort them if not already sorted
                    return sorted(v, key=lambda m: m.confidence, reverse=True)
        return v


class GeoHierarchy(BaseModel):
    """
    Full geographic hierarchy for a pincode or village.

    Represents the complete administrative hierarchy:
    state → district → subdistrict → village(s).
    """

    pincode: Optional[str] = Field(
        default=None,
        description="6-digit Indian postal code",
    )
    villages: List[str] = Field(
        default_factory=list,
        description="List of village/area names in this hierarchy",
    )
    subdistrict: Optional[str] = Field(
        default=None,
        description="Sub-district / tehsil name",
    )
    subdistrict_code: Optional[str] = Field(
        default=None,
        description="Sub-district code",
    )
    district: Optional[str] = Field(
        default=None,
        description="District name",
    )
    district_code: Optional[str] = Field(
        default=None,
        description="District code",
    )
    state: Optional[str] = Field(
        default=None,
        description="State name",
    )
    state_code: Optional[str] = Field(
        default=None,
        description="State code",
    )
    coordinates: List[dict] = Field(
        default_factory=list,
        description="List of coordinate dicts with 'latitude' and 'longitude' keys",
    )

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: Optional[str]) -> Optional[str]:
        """Validate pincode format when provided."""
        if v is not None and not PINCODE_PATTERN.match(v):
            raise ValueError(f"Invalid pincode format: '{v}'. Must be a 6-digit string.")
        return v
