"""
Unit tests for VillageRepository.

Tests query filtering, fuzzy matching, pincode lookups, district metrics,
state aggregation, geo hierarchy, caching, and input validation.
"""

import time
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from src.database.repository import (
    DistrictMetrics,
    FuzzyMatch,
    StateAggregation,
    TTLCache,
    VillageFilters,
    VillageRepository,
)
from src.database.models import VillageRecord


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_village_record(**overrides):
    """Create a mock VillageRecord with sensible defaults."""
    defaults = {
        "id": 1,
        "state_code": "02",
        "state_name": "Himachal Pradesh",
        "district_code": "023",
        "district_name": "Chamba",
        "subdistrict_code": "00083",
        "subdistrict_name": "Pangi",
        "village_code": "006673",
        "area_name": "Luj",
        "pincode": None,
        "latitude": None,
        "longitude": None,
    }
    defaults.update(overrides)

    record = MagicMock(spec=VillageRecord)
    for key, value in defaults.items():
        setattr(record, key, value)
    record.to_dict.return_value = defaults
    return record


@pytest.fixture
def mock_db_manager():
    """Create a mock DatabaseConnectionManager."""
    manager = MagicMock()
    return manager


@pytest.fixture
def repo(mock_db_manager):
    """Create a VillageRepository with mocked db_manager."""
    return VillageRepository(db_manager=mock_db_manager)


# ---------------------------------------------------------------------------
# TTLCache Tests
# ---------------------------------------------------------------------------


class TestTTLCache:
    """Test suite for TTLCache."""

    def test_set_and_get(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_key(self):
        cache = TTLCache(default_ttl=60)
        assert cache.get("nonexistent") is None

    def test_expiration(self):
        cache = TTLCache(default_ttl=1)
        cache.set("key1", "value1", ttl=0)
        # TTL of 0 means it expires immediately
        time.sleep(0.01)
        assert cache.get("key1") is None

    def test_custom_ttl(self):
        cache = TTLCache(default_ttl=1)
        cache.set("key1", "value1", ttl=60)
        assert cache.get("key1") == "value1"

    def test_invalidate(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "value1")
        cache.invalidate("key1")
        assert cache.get("key1") is None

    def test_invalidate_nonexistent(self):
        cache = TTLCache(default_ttl=60)
        # Should not raise
        cache.invalidate("nonexistent")

    def test_clear(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.clear()
        assert cache.get("key1") is None
        assert cache.get("key2") is None


# ---------------------------------------------------------------------------
# VillageRepository.query_villages Tests
# ---------------------------------------------------------------------------


class TestQueryVillages:
    """Test suite for query_villages method."""

    def test_query_with_state_filter(self, repo, mock_db_manager):
        """Test querying villages filtered by state."""
        record = _make_village_record()
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.offset.return_value = mock_query
        mock_query.all.return_value = [record]
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        filters = VillageFilters(state_name="Himachal Pradesh")
        results = repo.query_villages(filters)

        assert len(results) == 1
        assert results[0]["state_name"] == "Himachal Pradesh"

    def test_query_with_multiple_filters(self, repo, mock_db_manager):
        """Test querying with multiple filters applied."""
        record = _make_village_record()
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.offset.return_value = mock_query
        mock_query.all.return_value = [record]
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        filters = VillageFilters(
            state_name="Himachal Pradesh",
            district_name="Chamba",
            limit=50,
            offset=0,
        )
        results = repo.query_villages(filters)

        assert len(results) == 1
        # filter should have been called multiple times (state + district)
        assert mock_query.filter.call_count >= 2

    def test_query_with_no_filters(self, repo, mock_db_manager):
        """Test querying with no filters returns paginated results."""
        records = [_make_village_record(id=i) for i in range(3)]
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.offset.return_value = mock_query
        mock_query.all.return_value = records
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        filters = VillageFilters()
        results = repo.query_villages(filters)

        assert len(results) == 3

    def test_query_pagination(self, repo, mock_db_manager):
        """Test that limit and offset are applied."""
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.offset.return_value = mock_query
        mock_query.all.return_value = []
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        filters = VillageFilters(limit=10, offset=20)
        repo.query_villages(filters)

        mock_query.limit.assert_called_once_with(10)
        mock_query.offset.assert_called_once_with(20)


# ---------------------------------------------------------------------------
# VillageRepository.fuzzy_search_village Tests
# ---------------------------------------------------------------------------


class TestFuzzySearchVillage:
    """Test suite for fuzzy_search_village method."""

    def test_empty_name_returns_empty(self, repo):
        """Test that empty name returns empty list."""
        assert repo.fuzzy_search_village("") == []
        assert repo.fuzzy_search_village("   ") == []

    def test_fuzzy_search_uses_cache(self, repo):
        """Test that repeated searches use cache."""
        expected = [
            FuzzyMatch(
                village={"area_name": "Luj"},
                score=0.85,
                matched_name="Luj",
            )
        ]
        repo._cache.set("fuzzy:Luj:None:5:0.5", expected)

        results = repo.fuzzy_search_village("Luj")
        assert results == expected

    @patch.object(VillageRepository, "_fuzzy_search_pg_trgm")
    def test_fuzzy_search_pg_trgm_success(self, mock_pg_trgm, repo):
        """Test that pg_trgm is tried first."""
        expected = [
            FuzzyMatch(
                village={"area_name": "Luj"},
                score=0.9,
                matched_name="Luj",
            )
        ]
        mock_pg_trgm.return_value = expected

        results = repo.fuzzy_search_village("Luj")
        assert results == expected
        mock_pg_trgm.assert_called_once()

    @patch.object(VillageRepository, "_fuzzy_search_rapidfuzz")
    @patch.object(VillageRepository, "_fuzzy_search_pg_trgm")
    def test_fuzzy_search_falls_back_to_rapidfuzz(
        self, mock_pg_trgm, mock_rapidfuzz, repo
    ):
        """Test fallback to rapidfuzz when pg_trgm fails."""
        mock_pg_trgm.side_effect = Exception("pg_trgm not available")
        expected = [
            FuzzyMatch(
                village={"area_name": "Luj"},
                score=0.8,
                matched_name="Luj",
            )
        ]
        mock_rapidfuzz.return_value = expected

        results = repo.fuzzy_search_village("Luj")
        assert results == expected
        mock_rapidfuzz.assert_called_once()

    def test_fuzzy_search_with_state_filter(self, repo):
        """Test that state filter is passed through."""
        with patch.object(
            VillageRepository, "_fuzzy_search_pg_trgm", return_value=[]
        ) as mock_pg:
            repo.fuzzy_search_village("Luj", state="Himachal Pradesh")
            mock_pg.assert_called_once_with("Luj", "Himachal Pradesh", 5, 0.5)


# ---------------------------------------------------------------------------
# VillageRepository.get_village_by_pincode Tests
# ---------------------------------------------------------------------------


class TestGetVillageByPincode:
    """Test suite for get_village_by_pincode method."""

    def test_invalid_pincode_empty(self, repo):
        """Test that empty pincode raises ValueError."""
        with pytest.raises(ValueError, match="cannot be empty"):
            repo.get_village_by_pincode("")

    def test_invalid_pincode_format(self, repo):
        """Test that non-6-digit pincode raises ValueError."""
        with pytest.raises(ValueError, match="Invalid pincode format"):
            repo.get_village_by_pincode("123")

    def test_invalid_pincode_non_numeric(self, repo):
        """Test that non-numeric pincode raises ValueError."""
        with pytest.raises(ValueError, match="Invalid pincode format"):
            repo.get_village_by_pincode("abcdef")

    def test_valid_pincode_query(self, repo, mock_db_manager):
        """Test valid pincode lookup."""
        record = _make_village_record(pincode="110001")
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.all.return_value = [record]
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        results = repo.get_village_by_pincode("110001")
        assert len(results) == 1
        assert results[0]["pincode"] == "110001"

    def test_pincode_cache_hit(self, repo):
        """Test that cached pincode results are returned."""
        cached_data = [{"area_name": "Test Village", "pincode": "110001"}]
        repo._cache.set("pincode:110001", cached_data)

        results = repo.get_village_by_pincode("110001")
        assert results == cached_data


# ---------------------------------------------------------------------------
# VillageRepository.get_district_metrics Tests
# ---------------------------------------------------------------------------


class TestGetDistrictMetrics:
    """Test suite for get_district_metrics method."""

    def test_empty_district_raises(self, repo):
        """Test that empty district raises ValueError."""
        with pytest.raises(ValueError, match="District name cannot be empty"):
            repo.get_district_metrics("", "Himachal Pradesh")

    def test_empty_state_raises(self, repo):
        """Test that empty state raises ValueError."""
        with pytest.raises(ValueError, match="State name cannot be empty"):
            repo.get_district_metrics("Chamba", "")

    def test_district_metrics_query(self, repo, mock_db_manager):
        """Test district metrics aggregation."""
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.scalar.return_value = 150
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        metrics = repo.get_district_metrics("Chamba", "Himachal Pradesh")

        assert isinstance(metrics, DistrictMetrics)
        assert metrics.district_name == "Chamba"
        assert metrics.state_name == "Himachal Pradesh"
        assert metrics.village_count == 150

    def test_district_metrics_cache_hit(self, repo):
        """Test that cached district metrics are returned."""
        cached = DistrictMetrics(
            district_name="Chamba",
            state_name="Himachal Pradesh",
            village_count=100,
            subdistrict_count=5,
            has_pincode_count=0,
            has_coordinates_count=0,
        )
        repo._cache.set("district_metrics:Himachal Pradesh:Chamba", cached)

        result = repo.get_district_metrics("Chamba", "Himachal Pradesh")
        assert result == cached


# ---------------------------------------------------------------------------
# VillageRepository.aggregate_by_state Tests
# ---------------------------------------------------------------------------


class TestAggregateByState:
    """Test suite for aggregate_by_state method."""

    def test_empty_state_raises(self, repo):
        """Test that empty state raises ValueError."""
        with pytest.raises(ValueError, match="State name cannot be empty"):
            repo.aggregate_by_state("")

    def test_state_aggregation_query(self, repo, mock_db_manager):
        """Test state aggregation."""
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.scalar.return_value = 500
        mock_query.first.return_value = ("02",)
        mock_query.order_by.return_value = mock_query
        mock_query.all.return_value = [("Chamba",), ("Kangra",)]
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        result = repo.aggregate_by_state("Himachal Pradesh")

        assert isinstance(result, StateAggregation)
        assert result.state_name == "Himachal Pradesh"
        assert result.state_code == "02"

    def test_state_aggregation_cache_hit(self, repo):
        """Test that cached state aggregation is returned."""
        cached = StateAggregation(
            state_name="Himachal Pradesh",
            state_code="02",
            district_count=12,
            subdistrict_count=80,
            village_count=20000,
            districts=["Chamba", "Kangra"],
        )
        repo._cache.set("state_agg:Himachal Pradesh", cached)

        result = repo.aggregate_by_state("Himachal Pradesh")
        assert result == cached


# ---------------------------------------------------------------------------
# VillageRepository.get_geo_hierarchy Tests
# ---------------------------------------------------------------------------


class TestGetGeoHierarchy:
    """Test suite for get_geo_hierarchy method."""

    def test_empty_village_code_raises(self, repo):
        """Test that empty village code raises ValueError."""
        with pytest.raises(ValueError, match="Village code cannot be empty"):
            repo.get_geo_hierarchy("")

    def test_village_not_found(self, repo, mock_db_manager):
        """Test that None is returned when village not found."""
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = None
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        result = repo.get_geo_hierarchy("999999")
        assert result is None

    def test_village_found(self, repo, mock_db_manager):
        """Test that full hierarchy is returned for existing village."""
        record = _make_village_record(village_code="006673")
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.first.return_value = record
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        result = repo.get_geo_hierarchy("006673")

        assert result is not None
        assert result["village_code"] == "006673"
        assert result["area_name"] == "Luj"
        assert result["district_name"] == "Chamba"
        assert result["state_name"] == "Himachal Pradesh"


# ---------------------------------------------------------------------------
# VillageRepository._fuzzy_search_rapidfuzz Tests
# ---------------------------------------------------------------------------


class TestRapidfuzzFallback:
    """Test suite for rapidfuzz fallback fuzzy search."""

    def test_rapidfuzz_with_candidates(self, repo, mock_db_manager):
        """Test rapidfuzz matching with candidate records."""
        candidates = [
            _make_village_record(id=1, area_name="Luj"),
            _make_village_record(id=2, area_name="Lujh"),
            _make_village_record(id=3, area_name="Pangi"),
        ]
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.all.return_value = candidates
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        results = repo._fuzzy_search_rapidfuzz("Luj", None, 5, 0.5)

        # Should find matches for "Luj" and "Lujh" (high similarity)
        assert len(results) >= 1
        # Results should be sorted by score descending
        if len(results) > 1:
            assert results[0].score >= results[1].score

    def test_rapidfuzz_no_candidates(self, repo, mock_db_manager):
        """Test rapidfuzz with no candidates returns empty."""
        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_query.filter.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.all.return_value = []
        mock_session.query.return_value = mock_query
        mock_db_manager.session_scope.return_value.__enter__ = MagicMock(
            return_value=mock_session
        )
        mock_db_manager.session_scope.return_value.__exit__ = MagicMock(
            return_value=False
        )

        results = repo._fuzzy_search_rapidfuzz("XYZ", None, 5, 0.5)
        assert results == []


# ---------------------------------------------------------------------------
# VillageFilters Tests
# ---------------------------------------------------------------------------


class TestVillageFilters:
    """Test suite for VillageFilters dataclass."""

    def test_default_values(self):
        """Test default filter values."""
        filters = VillageFilters()
        assert filters.limit == 100
        assert filters.offset == 0
        assert filters.state_name is None
        assert filters.district_name is None

    def test_custom_values(self):
        """Test custom filter values."""
        filters = VillageFilters(
            state_name="Rajasthan",
            district_name="Jaipur",
            limit=50,
            offset=10,
        )
        assert filters.state_name == "Rajasthan"
        assert filters.district_name == "Jaipur"
        assert filters.limit == 50
        assert filters.offset == 10
