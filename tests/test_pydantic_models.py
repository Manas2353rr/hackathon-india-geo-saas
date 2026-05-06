"""
Unit tests for Pydantic data models (Tasks 5.1, 5.2, 5.3).

Tests cover:
- Core address models: AddressInput, ValidationResult, VillageMatch, GeoHierarchy
- Financial inclusion models: InclusionScore, PMJDYMetrics, UnbankedZone, DistrictRanking
- API request/response models: QueryRequest, OrchestratorResponse, AddressRequest,
  AddressResponse, ScoringRequest, ScoringResponse, HealthResponse
"""

import pytest
from pydantic import ValidationError

from src.models.address import (
    AddressInput,
    GeoHierarchy,
    ValidationResult,
    VillageMatch,
    INDIAN_STATES_AND_UTS,
)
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
from src.models.enums import RBIZoneType


# ===========================================================================
# Task 5.1: Core data models
# ===========================================================================


class TestAddressInput:
    """Tests for AddressInput model."""

    def test_valid_address_with_district(self):
        addr = AddressInput(village="Pangi", state="Himachal Pradesh", district="Chamba")
        assert addr.village == "Pangi"
        assert addr.state == "Himachal Pradesh"
        assert addr.district == "Chamba"

    def test_valid_address_with_pincode(self):
        addr = AddressInput(village="Pangi", state="Himachal Pradesh", pincode="176323")
        assert addr.pincode == "176323"

    def test_valid_address_with_subdistrict(self):
        addr = AddressInput(village="Pangi", state="Himachal Pradesh", subdistrict="Pangi")
        assert addr.subdistrict == "Pangi"

    def test_invalid_pincode_format(self):
        with pytest.raises(ValidationError, match="pincode"):
            AddressInput(village="Pangi", state="Himachal Pradesh", pincode="12345")

    def test_invalid_pincode_with_letters(self):
        with pytest.raises(ValidationError, match="pincode"):
            AddressInput(village="Pangi", state="Himachal Pradesh", pincode="12345A")

    def test_invalid_state(self):
        with pytest.raises(ValidationError, match="state"):
            AddressInput(village="Pangi", state="InvalidState", district="X")

    def test_disambiguation_required(self):
        with pytest.raises(ValidationError, match="disambiguation"):
            AddressInput(village="Pangi", state="Himachal Pradesh")

    def test_empty_village_rejected(self):
        with pytest.raises(ValidationError):
            AddressInput(village="", state="Himachal Pradesh", district="Chamba")

    def test_whitespace_village_rejected(self):
        with pytest.raises(ValidationError, match="village"):
            AddressInput(village="   ", state="Himachal Pradesh", district="Chamba")

    def test_village_stripped(self):
        addr = AddressInput(village="  Pangi  ", state="Himachal Pradesh", district="Chamba")
        assert addr.village == "Pangi"

    def test_all_indian_states_accepted(self):
        for state in INDIAN_STATES_AND_UTS:
            addr = AddressInput(village="Test", state=state, district="Test")
            assert addr.state == state


class TestVillageMatch:
    """Tests for VillageMatch model."""

    def test_valid_village_match(self):
        vm = VillageMatch(
            village_code="006673",
            area_name="Pangi",
            confidence=0.95,
            state_code="02",
            state_name="Himachal Pradesh",
            district_code="023",
            district_name="Chamba",
            subdistrict_code="00083",
            subdistrict_name="Pangi",
        )
        assert vm.confidence == 0.95
        assert vm.area_name == "Pangi"

    def test_confidence_lower_bound(self):
        vm = VillageMatch(
            village_code="006673", area_name="X", confidence=0.0,
            state_code="02", state_name="HP",
            district_code="023", district_name="C",
            subdistrict_code="00083", subdistrict_name="P",
        )
        assert vm.confidence == 0.0

    def test_confidence_upper_bound(self):
        vm = VillageMatch(
            village_code="006673", area_name="X", confidence=1.0,
            state_code="02", state_name="HP",
            district_code="023", district_name="C",
            subdistrict_code="00083", subdistrict_name="P",
        )
        assert vm.confidence == 1.0

    def test_confidence_above_1_rejected(self):
        with pytest.raises(ValidationError):
            VillageMatch(
                village_code="006673", area_name="X", confidence=1.1,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
            )

    def test_confidence_below_0_rejected(self):
        with pytest.raises(ValidationError):
            VillageMatch(
                village_code="006673", area_name="X", confidence=-0.1,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
            )

    def test_valid_latitude_longitude(self):
        vm = VillageMatch(
            village_code="006673", area_name="X", confidence=0.9,
            state_code="02", state_name="HP",
            district_code="023", district_name="C",
            subdistrict_code="00083", subdistrict_name="P",
            latitude=28.5, longitude=77.2,
        )
        assert vm.latitude == 28.5
        assert vm.longitude == 77.2

    def test_latitude_out_of_range(self):
        with pytest.raises(ValidationError, match="latitude"):
            VillageMatch(
                village_code="006673", area_name="X", confidence=0.9,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
                latitude=40.0,
            )

    def test_longitude_out_of_range(self):
        with pytest.raises(ValidationError, match="longitude"):
            VillageMatch(
                village_code="006673", area_name="X", confidence=0.9,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
                longitude=100.0,
            )

    def test_pincode_validation(self):
        with pytest.raises(ValidationError, match="pincode"):
            VillageMatch(
                village_code="006673", area_name="X", confidence=0.9,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
                pincode="ABC",
            )


class TestValidationResult:
    """Tests for ValidationResult model."""

    def test_valid_result(self):
        result = ValidationResult(
            is_valid=True,
            confidence=0.85,
            rbi_zone=RBIZoneType.rural,
        )
        assert result.is_valid is True
        assert result.confidence == 0.85

    def test_confidence_bounds(self):
        with pytest.raises(ValidationError):
            ValidationResult(is_valid=False, confidence=1.5)

    def test_alternative_matches_sorted(self):
        matches = [
            VillageMatch(
                village_code="001", area_name="A", confidence=0.5,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
            ),
            VillageMatch(
                village_code="002", area_name="B", confidence=0.9,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
            ),
        ]
        result = ValidationResult(
            is_valid=True, confidence=0.9, alternative_matches=matches
        )
        # Should be sorted descending by confidence
        assert result.alternative_matches[0].confidence >= result.alternative_matches[1].confidence

    def test_max_5_alternatives(self):
        matches = [
            VillageMatch(
                village_code=f"00{i}", area_name=f"V{i}", confidence=0.5 + i * 0.05,
                state_code="02", state_name="HP",
                district_code="023", district_name="C",
                subdistrict_code="00083", subdistrict_name="P",
            )
            for i in range(6)
        ]
        with pytest.raises(ValidationError):
            ValidationResult(is_valid=True, confidence=0.9, alternative_matches=matches)


class TestGeoHierarchy:
    """Tests for GeoHierarchy model."""

    def test_valid_geo_hierarchy(self):
        geo = GeoHierarchy(
            pincode="176323",
            villages=["Pangi", "Killar"],
            state="Himachal Pradesh",
            district="Chamba",
            subdistrict="Pangi",
        )
        assert geo.pincode == "176323"
        assert len(geo.villages) == 2

    def test_invalid_pincode(self):
        with pytest.raises(ValidationError, match="pincode"):
            GeoHierarchy(pincode="12345")

    def test_optional_fields(self):
        geo = GeoHierarchy()
        assert geo.pincode is None
        assert geo.villages == []
        assert geo.state is None


# ===========================================================================
# Task 5.2: Financial inclusion data models
# ===========================================================================


class TestInclusionScore:
    """Tests for InclusionScore model."""

    def test_valid_score(self):
        score = InclusionScore(
            district="Chamba",
            state="Himachal Pradesh",
            score=0.35,
            pmjdy_coverage=0.4,
            branch_density=5.2,
            atm_density=2.1,
            unbanked_population_estimate=50000,
            recommended_for_expansion=True,
        )
        assert score.score == 0.35
        assert score.recommended_for_expansion is True

    def test_score_above_1_rejected(self):
        with pytest.raises(ValidationError):
            InclusionScore(
                district="X", state="Y", score=1.5,
                pmjdy_coverage=0.4, branch_density=5.2, atm_density=2.1,
                unbanked_population_estimate=50000, recommended_for_expansion=True,
            )

    def test_score_below_0_rejected(self):
        with pytest.raises(ValidationError):
            InclusionScore(
                district="X", state="Y", score=-0.1,
                pmjdy_coverage=0.4, branch_density=5.2, atm_density=2.1,
                unbanked_population_estimate=50000, recommended_for_expansion=True,
            )

    def test_pmjdy_coverage_bounds(self):
        with pytest.raises(ValidationError):
            InclusionScore(
                district="X", state="Y", score=0.5,
                pmjdy_coverage=1.5, branch_density=5.2, atm_density=2.1,
                unbanked_population_estimate=50000, recommended_for_expansion=True,
            )

    def test_negative_branch_density_rejected(self):
        with pytest.raises(ValidationError):
            InclusionScore(
                district="X", state="Y", score=0.5,
                pmjdy_coverage=0.4, branch_density=-1.0, atm_density=2.1,
                unbanked_population_estimate=50000, recommended_for_expansion=True,
            )

    def test_negative_atm_density_rejected(self):
        with pytest.raises(ValidationError):
            InclusionScore(
                district="X", state="Y", score=0.5,
                pmjdy_coverage=0.4, branch_density=5.2, atm_density=-1.0,
                unbanked_population_estimate=50000, recommended_for_expansion=True,
            )

    def test_negative_unbanked_population_rejected(self):
        with pytest.raises(ValidationError):
            InclusionScore(
                district="X", state="Y", score=0.5,
                pmjdy_coverage=0.4, branch_density=5.2, atm_density=2.1,
                unbanked_population_estimate=-1, recommended_for_expansion=True,
            )


class TestPMJDYMetrics:
    """Tests for PMJDYMetrics model."""

    def test_valid_metrics(self):
        m = PMJDYMetrics(
            district="Chamba", state="Himachal Pradesh",
            total_accounts=100000, active_accounts=80000,
            zero_balance_accounts=20000, coverage_ratio=0.65,
            rupay_cards_issued=75000, average_balance=1500.0,
        )
        assert m.total_accounts == 100000
        assert m.coverage_ratio == 0.65

    def test_active_exceeds_total_rejected(self):
        with pytest.raises(ValidationError, match="Active accounts"):
            PMJDYMetrics(
                district="X", state="Y",
                total_accounts=100, active_accounts=200,
                zero_balance_accounts=0, coverage_ratio=0.5,
                rupay_cards_issued=50, average_balance=100.0,
            )

    def test_zero_balance_exceeds_total_rejected(self):
        with pytest.raises(ValidationError, match="Zero-balance"):
            PMJDYMetrics(
                district="X", state="Y",
                total_accounts=100, active_accounts=50,
                zero_balance_accounts=200, coverage_ratio=0.5,
                rupay_cards_issued=50, average_balance=100.0,
            )

    def test_coverage_ratio_bounds(self):
        with pytest.raises(ValidationError):
            PMJDYMetrics(
                district="X", state="Y",
                total_accounts=100, active_accounts=50,
                zero_balance_accounts=50, coverage_ratio=1.5,
                rupay_cards_issued=50, average_balance=100.0,
            )


class TestUnbankedZone:
    """Tests for UnbankedZone model."""

    def test_valid_zone(self):
        zone = UnbankedZone(
            district="Chamba", state="Himachal Pradesh",
            rbi_zone=RBIZoneType.rural, inclusion_score=0.25,
            population_estimate=30000, nearest_branch_distance_km=15.5,
            village_count=45, priority_level="high",
        )
        assert zone.rbi_zone == RBIZoneType.rural
        assert zone.priority_level == "high"

    def test_invalid_priority_level(self):
        with pytest.raises(ValidationError, match="priority"):
            UnbankedZone(
                district="X", state="Y",
                rbi_zone=RBIZoneType.rural, inclusion_score=0.25,
                population_estimate=30000, nearest_branch_distance_km=15.5,
                village_count=45, priority_level="invalid",
            )

    def test_inclusion_score_bounds(self):
        with pytest.raises(ValidationError):
            UnbankedZone(
                district="X", state="Y",
                rbi_zone=RBIZoneType.rural, inclusion_score=1.5,
                population_estimate=30000, nearest_branch_distance_km=15.5,
                village_count=45,
            )

    def test_rbi_zone_enum_values(self):
        """Verify all RBI zone types are accepted."""
        for zone_type in RBIZoneType:
            zone = UnbankedZone(
                district="X", state="Y",
                rbi_zone=zone_type, inclusion_score=0.3,
                population_estimate=1000, nearest_branch_distance_km=5.0,
                village_count=10,
            )
            assert zone.rbi_zone == zone_type


class TestDistrictRanking:
    """Tests for DistrictRanking model."""

    def test_valid_ranking(self):
        r = DistrictRanking(
            rank=1, district="Chamba", state="Himachal Pradesh",
            inclusion_score=0.25, village_count=100, unbanked_villages=75,
            expansion_potential="very_high", rbi_zone=RBIZoneType.rural,
        )
        assert r.rank == 1
        assert r.expansion_potential == "very_high"

    def test_invalid_expansion_potential(self):
        with pytest.raises(ValidationError, match="expansion"):
            DistrictRanking(
                rank=1, district="X", state="Y",
                inclusion_score=0.25, village_count=100, unbanked_villages=75,
                expansion_potential="invalid", rbi_zone=RBIZoneType.rural,
            )

    def test_unbanked_exceeds_total_rejected(self):
        with pytest.raises(ValidationError, match="Unbanked"):
            DistrictRanking(
                rank=1, district="X", state="Y",
                inclusion_score=0.25, village_count=50, unbanked_villages=100,
                expansion_potential="high", rbi_zone=RBIZoneType.rural,
            )

    def test_rank_must_be_positive(self):
        with pytest.raises(ValidationError):
            DistrictRanking(
                rank=0, district="X", state="Y",
                inclusion_score=0.25, village_count=100, unbanked_villages=75,
                expansion_potential="high", rbi_zone=RBIZoneType.rural,
            )


class TestRBIZoneType:
    """Tests for RBIZoneType enum."""

    def test_all_zone_values(self):
        assert RBIZoneType.rural.value == "rural"
        assert RBIZoneType.semi_urban.value == "semi-urban"
        assert RBIZoneType.urban.value == "urban"
        assert RBIZoneType.metro.value == "metro"

    def test_enum_has_four_values(self):
        assert len(RBIZoneType) == 4


# ===========================================================================
# Task 5.3: API request/response models
# ===========================================================================


class TestQueryRequest:
    """Tests for QueryRequest model."""

    def test_valid_query(self):
        qr = QueryRequest(query="Find unbanked villages in Rajasthan")
        assert qr.query == "Find unbanked villages in Rajasthan"
        assert qr.session_id is None

    def test_query_max_length(self):
        with pytest.raises(ValidationError):
            QueryRequest(query="x" * 1001)

    def test_query_at_max_length(self):
        qr = QueryRequest(query="x" * 1000)
        assert len(qr.query) == 1000

    def test_empty_query_rejected(self):
        with pytest.raises(ValidationError):
            QueryRequest(query="")

    def test_whitespace_query_rejected(self):
        with pytest.raises(ValidationError, match="[Qq]uery"):
            QueryRequest(query="   ")

    def test_valid_session_id(self):
        qr = QueryRequest(
            query="test", session_id="550e8400-e29b-41d4-a716-446655440000"
        )
        assert qr.session_id == "550e8400-e29b-41d4-a716-446655440000"

    def test_invalid_session_id(self):
        with pytest.raises(ValidationError, match="session_id"):
            QueryRequest(query="test", session_id="not-a-uuid")

    def test_optional_context(self):
        qr = QueryRequest(query="test", context={"key": "value"})
        assert qr.context == {"key": "value"}


class TestOrchestratorResponse:
    """Tests for OrchestratorResponse model."""

    def test_valid_response(self):
        resp = OrchestratorResponse(
            answer="Found 5 unbanked villages",
            agents_invoked=["kyc_agent"],
            session_id="550e8400-e29b-41d4-a716-446655440000",
            trace_id="660e8400-e29b-41d4-a716-446655440000",
        )
        assert resp.answer == "Found 5 unbanked villages"
        assert "kyc_agent" in resp.agents_invoked

    def test_invalid_session_id(self):
        with pytest.raises(ValidationError, match="session_id"):
            OrchestratorResponse(
                answer="test",
                session_id="invalid",
                trace_id="660e8400-e29b-41d4-a716-446655440000",
            )

    def test_invalid_trace_id(self):
        with pytest.raises(ValidationError, match="trace_id"):
            OrchestratorResponse(
                answer="test",
                session_id="550e8400-e29b-41d4-a716-446655440000",
                trace_id="invalid",
            )

    def test_empty_answer_rejected(self):
        with pytest.raises(ValidationError):
            OrchestratorResponse(
                answer="",
                session_id="550e8400-e29b-41d4-a716-446655440000",
                trace_id="660e8400-e29b-41d4-a716-446655440000",
            )


class TestAddressRequest:
    """Tests for AddressRequest model."""

    def test_valid_request(self):
        req = AddressRequest(village="Pangi", state="Himachal Pradesh", district="Chamba")
        assert req.village == "Pangi"
        assert req.fuzzy_threshold == 0.5
        assert req.max_alternatives == 5

    def test_invalid_pincode(self):
        with pytest.raises(ValidationError, match="pincode"):
            AddressRequest(village="Pangi", state="HP", pincode="ABC")

    def test_fuzzy_threshold_bounds(self):
        with pytest.raises(ValidationError):
            AddressRequest(village="Pangi", state="HP", fuzzy_threshold=1.5)


class TestScoringRequest:
    """Tests for ScoringRequest model."""

    def test_valid_request(self):
        req = ScoringRequest(district="Chamba", state="Himachal Pradesh")
        assert req.district == "Chamba"
        assert req.include_pmjdy is True
        assert req.include_unbanked_zones is True

    def test_unbanked_threshold_bounds(self):
        with pytest.raises(ValidationError):
            ScoringRequest(district="X", state="Y", unbanked_threshold=1.5)


class TestAddressResponse:
    """Tests for AddressResponse model."""

    def test_valid_response(self):
        resp = AddressResponse(success=True, processing_time_ms=150.5)
        assert resp.success is True
        assert resp.result is None

    def test_negative_processing_time_rejected(self):
        with pytest.raises(ValidationError):
            AddressResponse(success=True, processing_time_ms=-1.0)


class TestScoringResponse:
    """Tests for ScoringResponse model."""

    def test_valid_response(self):
        resp = ScoringResponse(success=True, processing_time_ms=200.0)
        assert resp.success is True
        assert resp.inclusion_score is None

    def test_negative_processing_time_rejected(self):
        with pytest.raises(ValidationError):
            ScoringResponse(success=True, processing_time_ms=-1.0)


class TestHealthResponse:
    """Tests for HealthResponse model."""

    def test_valid_healthy(self):
        resp = HealthResponse(status="healthy", database_connected=True)
        assert resp.status == "healthy"

    def test_valid_unhealthy(self):
        resp = HealthResponse(status="unhealthy", database_connected=False)
        assert resp.status == "unhealthy"

    def test_valid_degraded(self):
        resp = HealthResponse(status="degraded", database_connected=True)
        assert resp.status == "degraded"

    def test_invalid_status(self):
        with pytest.raises(ValidationError, match="status"):
            HealthResponse(status="invalid", database_connected=True)

    def test_has_timestamp(self):
        resp = HealthResponse(status="healthy", database_connected=True)
        assert resp.timestamp is not None

    def test_default_version(self):
        resp = HealthResponse(status="healthy", database_connected=True)
        assert resp.version == "0.1.0"


class TestErrorResponse:
    """Tests for ErrorResponse model."""

    def test_valid_error(self):
        err = ErrorResponse(
            error="NOT_FOUND", message="Resource not found", status_code=404
        )
        assert err.error == "NOT_FOUND"
        assert err.status_code == 404

    def test_status_code_bounds(self):
        with pytest.raises(ValidationError):
            ErrorResponse(error="X", message="Y", status_code=200)

    def test_has_timestamp(self):
        err = ErrorResponse(error="X", message="Y", status_code=500)
        assert err.timestamp is not None
