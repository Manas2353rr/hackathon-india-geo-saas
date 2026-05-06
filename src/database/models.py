"""
SQLAlchemy ORM models for the India Geo SaaS Platform.

This module defines the database models mapping to the actual NeonDB tables.
The VillageRecord model matches the real CSV data schema with columns:
state_code, state_name, district_code, district_name, subdistrict_code,
subdistrict_name, village_code, area_name.

Additional nullable columns (pincode, latitude, longitude) are included
for future data enrichment.

Uses SQLAlchemy 2.0 declarative style with mapped_column.
"""

import re
from typing import Optional

from sqlalchemy import Index, String, Float, func
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    validates,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    pass


class VillageRecord(Base):
    """
    ORM model for the villages table in NeonDB.

    Maps to the `villages` table containing 619,253 Indian village/area
    records from Census data with administrative hierarchy codes.

    Actual CSV columns:
        state_code, state_name, district_code, district_name,
        subdistrict_code, subdistrict_name, village_code, area_name

    Additional columns for future enrichment:
        pincode, latitude, longitude

    Attributes:
        id: Auto-generated primary key
        state_code: State code (e.g., "02")
        state_name: State name (e.g., "Himachal Pradesh")
        district_code: District code (e.g., "023")
        district_name: District name (e.g., "Chamba")
        subdistrict_code: Sub-district code (e.g., "00083")
        subdistrict_name: Sub-district name (e.g., "Pangi")
        village_code: Village code (e.g., "006673")
        area_name: Area/village name (e.g., "R.F.Luj (6)")
        pincode: Optional 6-digit postal code (for future enrichment)
        latitude: Optional geographic latitude (for future enrichment)
        longitude: Optional geographic longitude (for future enrichment)
    """

    __tablename__ = "villages"

    # Primary key - auto-generated id
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # Core fields from actual CSV data
    state_code: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="State code (e.g., '02')"
    )
    state_name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="State name (e.g., 'Himachal Pradesh')"
    )
    district_code: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="District code (e.g., '023')"
    )
    district_name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="District name (e.g., 'Chamba')"
    )
    subdistrict_code: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="Sub-district code (e.g., '00083')"
    )
    subdistrict_name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Sub-district name (e.g., 'Pangi')"
    )
    village_code: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="Village code (e.g., '006673')"
    )
    area_name: Mapped[str] = mapped_column(
        String(200), nullable=False, comment="Area/village name (e.g., 'R.F.Luj (6)')"
    )

    # Future enrichment fields (nullable)
    pincode: Mapped[Optional[str]] = mapped_column(
        String(6), nullable=True, comment="6-digit Indian postal code (future enrichment)"
    )
    latitude: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True, comment="Geographic latitude (8.0 to 37.0, future enrichment)"
    )
    longitude: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True, comment="Geographic longitude (68.0 to 97.0, future enrichment)"
    )

    # Table-level indexes and constraints
    __table_args__ = (
        # Index on state_code for state-level filtering
        Index("ix_villages_state_code", "state_code"),
        # Index on state_name for state-level queries
        Index("ix_villages_state_name", "state_name"),
        # Index on district_code for district-level filtering
        Index("ix_villages_district_code", "district_code"),
        # Index on district_name for district-level queries
        Index("ix_villages_district_name", "district_name"),
        # Composite index on state_name + district_name for filtered aggregations
        Index("ix_villages_state_district", "state_name", "district_name"),
        # Index on village_code for direct lookups
        Index("ix_villages_village_code", "village_code"),
        # Index on pincode for future enrichment lookups
        Index("ix_villages_pincode", "pincode"),
        # Full-text search index using PostgreSQL GIN trigram index
        # Enables fuzzy matching on area_name via pg_trgm extension
        Index(
            "ix_villages_area_name_trgm",
            "area_name",
            postgresql_using="gin",
            postgresql_ops={"area_name": "gin_trgm_ops"},
        ),
    )

    # Validation constants
    PINCODE_PATTERN = re.compile(r"^\d{6}$")
    LATITUDE_MIN = 8.0
    LATITUDE_MAX = 37.0
    LONGITUDE_MIN = 68.0
    LONGITUDE_MAX = 97.0
    AREA_NAME_MAX_LENGTH = 200

    @validates("area_name")
    def validate_area_name(self, key: str, value: str) -> str:
        """
        Validate that area_name is non-empty and within max length.

        Args:
            key: Field name
            value: Area name to validate

        Returns:
            Validated area name

        Raises:
            ValueError: If area_name is empty or exceeds 200 characters
        """
        if value is not None:
            if not value.strip():
                raise ValueError("Area name cannot be empty.")
            if len(value) > self.AREA_NAME_MAX_LENGTH:
                raise ValueError(
                    f"Area name exceeds maximum length of {self.AREA_NAME_MAX_LENGTH} "
                    f"characters (got {len(value)})."
                )
        return value

    @validates("state_name")
    def validate_state_name(self, key: str, value: str) -> str:
        """
        Validate that state_name is non-empty.

        Args:
            key: Field name
            value: State name to validate

        Returns:
            Validated state name

        Raises:
            ValueError: If state_name is empty
        """
        if value is not None and not value.strip():
            raise ValueError("State name cannot be empty.")
        return value

    @validates("district_name")
    def validate_district_name(self, key: str, value: str) -> str:
        """
        Validate that district_name is non-empty.

        Args:
            key: Field name
            value: District name to validate

        Returns:
            Validated district name

        Raises:
            ValueError: If district_name is empty
        """
        if value is not None and not value.strip():
            raise ValueError("District name cannot be empty.")
        return value

    @validates("subdistrict_name")
    def validate_subdistrict_name(self, key: str, value: str) -> str:
        """
        Validate that subdistrict_name is non-empty.

        Args:
            key: Field name
            value: Sub-district name to validate

        Returns:
            Validated sub-district name

        Raises:
            ValueError: If subdistrict_name is empty
        """
        if value is not None and not value.strip():
            raise ValueError("Sub-district name cannot be empty.")
        return value

    @validates("pincode")
    def validate_pincode(self, key: str, value: Optional[str]) -> Optional[str]:
        """
        Validate that pincode is a 6-digit string (when provided).

        Args:
            key: Field name
            value: Pincode value to validate

        Returns:
            Validated pincode string or None

        Raises:
            ValueError: If pincode is not a valid 6-digit string
        """
        if value is not None and not self.PINCODE_PATTERN.match(str(value)):
            raise ValueError(
                f"Invalid pincode format: '{value}'. Must be a 6-digit string."
            )
        return value

    @validates("latitude")
    def validate_latitude(self, key: str, value: Optional[float]) -> Optional[float]:
        """
        Validate that latitude is within India's range (8.0 to 37.0).

        Args:
            key: Field name
            value: Latitude value to validate

        Returns:
            Validated latitude value

        Raises:
            ValueError: If latitude is outside valid range
        """
        if value is not None:
            if not (self.LATITUDE_MIN <= value <= self.LATITUDE_MAX):
                raise ValueError(
                    f"Invalid latitude: {value}. "
                    f"Must be between {self.LATITUDE_MIN} and {self.LATITUDE_MAX} "
                    f"(India's latitude range)."
                )
        return value

    @validates("longitude")
    def validate_longitude(self, key: str, value: Optional[float]) -> Optional[float]:
        """
        Validate that longitude is within India's range (68.0 to 97.0).

        Args:
            key: Field name
            value: Longitude value to validate

        Returns:
            Validated longitude value

        Raises:
            ValueError: If longitude is outside valid range
        """
        if value is not None:
            if not (self.LONGITUDE_MIN <= value <= self.LONGITUDE_MAX):
                raise ValueError(
                    f"Invalid longitude: {value}. "
                    f"Must be between {self.LONGITUDE_MIN} and {self.LONGITUDE_MAX} "
                    f"(India's longitude range)."
                )
        return value

    @validates("state_code")
    def validate_state_code(self, key: str, value: str) -> str:
        """
        Validate that state_code is non-empty.

        Args:
            key: Field name
            value: State code to validate

        Returns:
            Validated state code

        Raises:
            ValueError: If state_code is empty
        """
        if value is not None and not value.strip():
            raise ValueError("State code cannot be empty.")
        return value

    @validates("district_code")
    def validate_district_code(self, key: str, value: str) -> str:
        """
        Validate that district_code is non-empty.

        Args:
            key: Field name
            value: District code to validate

        Returns:
            Validated district code

        Raises:
            ValueError: If district_code is empty
        """
        if value is not None and not value.strip():
            raise ValueError("District code cannot be empty.")
        return value

    @validates("subdistrict_code")
    def validate_subdistrict_code(self, key: str, value: str) -> str:
        """
        Validate that subdistrict_code is non-empty.

        Args:
            key: Field name
            value: Sub-district code to validate

        Returns:
            Validated sub-district code

        Raises:
            ValueError: If subdistrict_code is empty
        """
        if value is not None and not value.strip():
            raise ValueError("Sub-district code cannot be empty.")
        return value

    @validates("village_code")
    def validate_village_code(self, key: str, value: str) -> str:
        """
        Validate that village_code is non-empty.

        Args:
            key: Field name
            value: Village code to validate

        Returns:
            Validated village code

        Raises:
            ValueError: If village_code is empty
        """
        if value is not None and not value.strip():
            raise ValueError("Village code cannot be empty.")
        return value

    def __repr__(self) -> str:
        """Return string representation of VillageRecord."""
        return (
            f"<VillageRecord("
            f"area_name='{self.area_name}', "
            f"village_code='{self.village_code}', "
            f"district_name='{self.district_name}', "
            f"state_name='{self.state_name}'"
            f")>"
        )

    def to_dict(self) -> dict:
        """
        Convert the VillageRecord to a dictionary.

        Returns:
            Dictionary representation of the village record.
        """
        return {
            "id": self.id,
            "state_code": self.state_code,
            "state_name": self.state_name,
            "district_code": self.district_code,
            "district_name": self.district_name,
            "subdistrict_code": self.subdistrict_code,
            "subdistrict_name": self.subdistrict_name,
            "village_code": self.village_code,
            "area_name": self.area_name,
            "pincode": self.pincode,
            "latitude": self.latitude,
            "longitude": self.longitude,
        }
