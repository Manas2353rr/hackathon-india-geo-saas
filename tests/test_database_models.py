"""
Unit tests for SQLAlchemy ORM models.

Tests validation constraints, model creation, and index definitions
for the VillageRecord model matching the actual CSV schema.
"""

import pytest

from src.database.models import Base, VillageRecord


class TestVillageRecordCreation:
    """Tests for VillageRecord model instantiation."""

    def test_create_valid_village_record(self):
        """Test creating a VillageRecord with all valid fields from actual CSV data."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="R.F.Luj (6)",
        )
        assert record.state_code == "02"
        assert record.state_name == "Himachal Pradesh"
        assert record.district_code == "023"
        assert record.district_name == "Chamba"
        assert record.subdistrict_code == "00083"
        assert record.subdistrict_name == "Pangi"
        assert record.village_code == "006673"
        assert record.area_name == "R.F.Luj (6)"

    def test_create_village_record_with_enrichment_fields(self):
        """Test creating a VillageRecord with optional enrichment fields."""
        record = VillageRecord(
            state_code="08",
            state_name="Rajasthan",
            district_code="101",
            district_name="Jaipur",
            subdistrict_code="00501",
            subdistrict_name="Jaipur",
            village_code="012345",
            area_name="Ramnagar",
            pincode="302001",
            latitude=26.9124,
            longitude=75.7873,
        )
        assert record.pincode == "302001"
        assert record.latitude == 26.9124
        assert record.longitude == 75.7873

    def test_create_village_record_enrichment_fields_none(self):
        """Test creating a VillageRecord with enrichment fields as None."""
        record = VillageRecord(
            state_code="07",
            state_name="Delhi",
            district_code="050",
            district_name="New Delhi",
            subdistrict_code="00200",
            subdistrict_name="New Delhi",
            village_code="001001",
            area_name="Testville",
            pincode=None,
            latitude=None,
            longitude=None,
        )
        assert record.pincode is None
        assert record.latitude is None
        assert record.longitude is None

    def test_village_record_repr(self):
        """Test string representation of VillageRecord."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="R.F.Luj (6)",
        )
        repr_str = repr(record)
        assert "R.F.Luj (6)" in repr_str
        assert "006673" in repr_str
        assert "Chamba" in repr_str
        assert "Himachal Pradesh" in repr_str

    def test_village_record_to_dict(self):
        """Test converting VillageRecord to dictionary."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="R.F.Luj (6)",
            pincode="171004",
            latitude=32.5,
            longitude=76.5,
        )
        result = record.to_dict()
        assert result["state_code"] == "02"
        assert result["state_name"] == "Himachal Pradesh"
        assert result["district_code"] == "023"
        assert result["district_name"] == "Chamba"
        assert result["subdistrict_code"] == "00083"
        assert result["subdistrict_name"] == "Pangi"
        assert result["village_code"] == "006673"
        assert result["area_name"] == "R.F.Luj (6)"
        assert result["pincode"] == "171004"
        assert result["latitude"] == 32.5
        assert result["longitude"] == 76.5


class TestVillageRecordAreaNameValidation:
    """Tests for area_name validation."""

    def test_valid_area_name(self):
        """Test a normal area name passes validation."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Ramnagar",
        )
        assert record.area_name == "Ramnagar"

    def test_area_name_with_special_chars(self):
        """Test area name with parentheses and dots (common in CSV data)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="R.F.Luj  (6)",
        )
        assert record.area_name == "R.F.Luj  (6)"

    def test_empty_area_name_raises_error(self):
        """Test that an empty area name raises ValueError."""
        with pytest.raises(ValueError, match="Area name cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="",
            )

    def test_whitespace_only_area_name_raises_error(self):
        """Test that whitespace-only area name raises ValueError."""
        with pytest.raises(ValueError, match="Area name cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="   ",
            )

    def test_area_name_exceeds_max_length(self):
        """Test that area name exceeding 200 chars raises ValueError."""
        long_name = "A" * 201
        with pytest.raises(ValueError, match="exceeds maximum length"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name=long_name,
            )

    def test_area_name_at_max_length(self):
        """Test that area name at exactly 200 chars is valid."""
        name_200 = "A" * 200
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name=name_200,
        )
        assert record.area_name == name_200


class TestVillageRecordCodeValidation:
    """Tests for code field validations."""

    def test_empty_state_code_raises_error(self):
        """Test that empty state_code raises ValueError."""
        with pytest.raises(ValueError, match="State code cannot be empty"):
            VillageRecord(
                state_code="",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
            )

    def test_empty_district_code_raises_error(self):
        """Test that empty district_code raises ValueError."""
        with pytest.raises(ValueError, match="District code cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
            )

    def test_empty_subdistrict_code_raises_error(self):
        """Test that empty subdistrict_code raises ValueError."""
        with pytest.raises(ValueError, match="Sub-district code cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
            )

    def test_empty_village_code_raises_error(self):
        """Test that empty village_code raises ValueError."""
        with pytest.raises(ValueError, match="Village code cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="",
                area_name="Test",
            )

    def test_whitespace_state_code_raises_error(self):
        """Test that whitespace-only state_code raises ValueError."""
        with pytest.raises(ValueError, match="State code cannot be empty"):
            VillageRecord(
                state_code="   ",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
            )


class TestVillageRecordNameValidation:
    """Tests for name field validations."""

    def test_empty_state_name_raises_error(self):
        """Test that empty state_name raises ValueError."""
        with pytest.raises(ValueError, match="State name cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
            )

    def test_empty_district_name_raises_error(self):
        """Test that empty district_name raises ValueError."""
        with pytest.raises(ValueError, match="District name cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
            )

    def test_empty_subdistrict_name_raises_error(self):
        """Test that empty subdistrict_name raises ValueError."""
        with pytest.raises(ValueError, match="Sub-district name cannot be empty"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="",
                village_code="006673",
                area_name="Test",
            )


class TestVillageRecordPincodeValidation:
    """Tests for pincode validation (future enrichment field)."""

    def test_valid_pincode_six_digits(self):
        """Test that a valid 6-digit pincode passes validation."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            pincode="110001",
        )
        assert record.pincode == "110001"

    def test_pincode_none_is_valid(self):
        """Test that None pincode is accepted (optional field)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            pincode=None,
        )
        assert record.pincode is None

    def test_invalid_pincode_too_short(self):
        """Test that a pincode with fewer than 6 digits raises ValueError."""
        with pytest.raises(ValueError, match="Invalid pincode format"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                pincode="12345",
            )

    def test_invalid_pincode_too_long(self):
        """Test that a pincode with more than 6 digits raises ValueError."""
        with pytest.raises(ValueError, match="Invalid pincode format"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                pincode="1234567",
            )

    def test_invalid_pincode_with_letters(self):
        """Test that a pincode containing letters raises ValueError."""
        with pytest.raises(ValueError, match="Invalid pincode format"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                pincode="12AB56",
            )


class TestVillageRecordLatitudeValidation:
    """Tests for latitude validation (future enrichment field)."""

    def test_valid_latitude_minimum(self):
        """Test latitude at minimum boundary (8.0)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            latitude=8.0,
        )
        assert record.latitude == 8.0

    def test_valid_latitude_maximum(self):
        """Test latitude at maximum boundary (37.0)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            latitude=37.0,
        )
        assert record.latitude == 37.0

    def test_invalid_latitude_below_minimum(self):
        """Test latitude below India's minimum (< 8.0) raises ValueError."""
        with pytest.raises(ValueError, match="Invalid latitude"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                latitude=7.9,
            )

    def test_invalid_latitude_above_maximum(self):
        """Test latitude above India's maximum (> 37.0) raises ValueError."""
        with pytest.raises(ValueError, match="Invalid latitude"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                latitude=37.1,
            )

    def test_latitude_none_is_valid(self):
        """Test that None latitude is accepted (optional field)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            latitude=None,
        )
        assert record.latitude is None


class TestVillageRecordLongitudeValidation:
    """Tests for longitude validation (future enrichment field)."""

    def test_valid_longitude_minimum(self):
        """Test longitude at minimum boundary (68.0)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            longitude=68.0,
        )
        assert record.longitude == 68.0

    def test_valid_longitude_maximum(self):
        """Test longitude at maximum boundary (97.0)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            longitude=97.0,
        )
        assert record.longitude == 97.0

    def test_invalid_longitude_below_minimum(self):
        """Test longitude below India's minimum (< 68.0) raises ValueError."""
        with pytest.raises(ValueError, match="Invalid longitude"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                longitude=67.9,
            )

    def test_invalid_longitude_above_maximum(self):
        """Test longitude above India's maximum (> 97.0) raises ValueError."""
        with pytest.raises(ValueError, match="Invalid longitude"):
            VillageRecord(
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="023",
                district_name="Chamba",
                subdistrict_code="00083",
                subdistrict_name="Pangi",
                village_code="006673",
                area_name="Test",
                longitude=97.1,
            )

    def test_longitude_none_is_valid(self):
        """Test that None longitude is accepted (optional field)."""
        record = VillageRecord(
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
            village_code="006673",
            area_name="Test",
            longitude=None,
        )
        assert record.longitude is None


class TestVillageRecordTableConfiguration:
    """Tests for table configuration and indexes."""

    def test_table_name(self):
        """Test that the model maps to the 'villages' table."""
        assert VillageRecord.__tablename__ == "villages"

    def test_indexes_defined(self):
        """Test that all required indexes are defined in table args."""
        table = VillageRecord.__table__
        index_names = {idx.name for idx in table.indexes}

        # Verify required indexes exist
        assert "ix_villages_state_code" in index_names
        assert "ix_villages_state_name" in index_names
        assert "ix_villages_district_code" in index_names
        assert "ix_villages_district_name" in index_names
        assert "ix_villages_state_district" in index_names
        assert "ix_villages_village_code" in index_names
        assert "ix_villages_pincode" in index_names
        assert "ix_villages_area_name_trgm" in index_names

    def test_trigram_index_uses_gin(self):
        """Test that the area_name trigram index uses GIN."""
        table = VillageRecord.__table__
        trgm_index = None
        for idx in table.indexes:
            if idx.name == "ix_villages_area_name_trgm":
                trgm_index = idx
                break

        assert trgm_index is not None
        assert trgm_index.kwargs.get("postgresql_using") == "gin"

    def test_model_inherits_from_base(self):
        """Test that VillageRecord inherits from Base."""
        assert issubclass(VillageRecord, Base)
