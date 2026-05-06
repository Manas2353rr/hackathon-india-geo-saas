"""
Village database query repository with fuzzy matching and caching.

This module provides the VillageRepository class for querying the villages
table in NeonDB PostgreSQL. It supports flexible filtering, fuzzy name
matching via pg_trgm (with rapidfuzz fallback), parameterized queries for
SQL injection prevention, and in-memory TTL caching for frequently accessed data.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from rapidfuzz import fuzz, process
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from src.database.connection import get_db_manager
from src.database.models import VillageRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# In-memory TTL cache
# ---------------------------------------------------------------------------

@dataclass
class _CacheEntry:
    """Single cache entry with expiration timestamp."""
    value: Any
    expires_at: float


class TTLCache:
    """
    Simple in-memory TTL cache for query results.

    Provides thread-safe-ish caching with configurable TTL per entry.
    Designed for caching frequently accessed district metrics and
    aggregation results.
    """

    def __init__(self, default_ttl: int = 3600):
        """
        Initialize TTL cache.

        Args:
            default_ttl: Default time-to-live in seconds (default: 1 hour).
        """
        self._store: Dict[str, _CacheEntry] = {}
        self.default_ttl = default_ttl

    def get(self, key: str) -> Optional[Any]:
        """
        Get a value from cache if it exists and hasn't expired.

        Args:
            key: Cache key.

        Returns:
            Cached value or None if not found/expired.
        """
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.time() > entry.expires_at:
            del self._store[key]
            return None
        return entry.value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Store a value in cache with TTL.

        Args:
            key: Cache key.
            value: Value to cache.
            ttl: Time-to-live in seconds. Uses default_ttl if not specified.
        """
        ttl = ttl if ttl is not None else self.default_ttl
        self._store[key] = _CacheEntry(
            value=value,
            expires_at=time.time() + ttl,
        )

    def invalidate(self, key: str) -> None:
        """Remove a specific key from cache."""
        self._store.pop(key, None)

    def clear(self) -> None:
        """Clear all cached entries."""
        self._store.clear()


# ---------------------------------------------------------------------------
# Village Repository
# ---------------------------------------------------------------------------

@dataclass
class VillageFilters:
    """
    Filters for querying villages.

    All filters are optional. When multiple filters are provided,
    they are combined with AND logic.
    """
    state_name: Optional[str] = None
    state_code: Optional[str] = None
    district_name: Optional[str] = None
    district_code: Optional[str] = None
    subdistrict_name: Optional[str] = None
    subdistrict_code: Optional[str] = None
    village_code: Optional[str] = None
    area_name: Optional[str] = None
    pincode: Optional[str] = None
    limit: int = 100
    offset: int = 0


@dataclass
class FuzzyMatch:
    """Result of a fuzzy village name search."""
    village: Dict[str, Any]
    score: float
    matched_name: str


@dataclass
class DistrictMetrics:
    """Aggregated metrics for a district."""
    district_name: str
    state_name: str
    village_count: int
    subdistrict_count: int
    has_pincode_count: int
    has_coordinates_count: int


@dataclass
class StateAggregation:
    """Aggregated metrics for a state."""
    state_name: str
    state_code: str
    district_count: int
    subdistrict_count: int
    village_count: int
    districts: List[str] = field(default_factory=list)


class VillageRepository:
    """
    Repository for querying village records from NeonDB PostgreSQL.

    Provides methods for flexible filtering, fuzzy name matching,
    pincode lookups, district metrics, and state-level aggregations.
    All queries use parameterized statements to prevent SQL injection.

    Features:
        - Flexible multi-field filtering with pagination
        - Fuzzy village name matching (pg_trgm with rapidfuzz fallback)
        - In-memory TTL caching for metrics and aggregations
        - Parameterized queries throughout (SQL injection safe)
    """

    # Cache TTL constants (seconds)
    CACHE_TTL_DISTRICT_METRICS = 21600  # 6 hours
    CACHE_TTL_STATE_AGGREGATION = 21600  # 6 hours
    CACHE_TTL_PINCODE = 86400  # 24 hours
    CACHE_TTL_FUZZY = 3600  # 1 hour

    def __init__(self, db_manager=None, cache: Optional[TTLCache] = None):
        """
        Initialize VillageRepository.

        Args:
            db_manager: DatabaseConnectionManager instance. If None, uses
                the global singleton from get_db_manager().
            cache: Optional TTLCache instance. If None, creates a new one.
        """
        self._db_manager = db_manager
        self._cache = cache or TTLCache(default_ttl=3600)

    @property
    def db_manager(self):
        """Lazy-load database manager."""
        if self._db_manager is None:
            self._db_manager = get_db_manager()
        return self._db_manager

    # ------------------------------------------------------------------
    # Public query methods
    # ------------------------------------------------------------------

    def query_villages(self, filters: VillageFilters) -> List[Dict[str, Any]]:
        """
        Query villages with flexible filters.

        Supports filtering by state, district, subdistrict, village code,
        area name, and pincode. Results are paginated via limit/offset.

        Args:
            filters: VillageFilters dataclass with query parameters.

        Returns:
            List of village records as dictionaries.

        Raises:
            RuntimeError: If database session is not available.
        """
        logger.info(
            "Querying villages with filters: state=%s, district=%s, limit=%d, offset=%d",
            filters.state_name,
            filters.district_name,
            filters.limit,
            filters.offset,
        )

        with self.db_manager.session_scope() as session:
            query = session.query(VillageRecord)

            # Apply filters using parameterized conditions
            if filters.state_name:
                query = query.filter(
                    VillageRecord.state_name == filters.state_name
                )
            if filters.state_code:
                query = query.filter(
                    VillageRecord.state_code == filters.state_code
                )
            if filters.district_name:
                query = query.filter(
                    VillageRecord.district_name == filters.district_name
                )
            if filters.district_code:
                query = query.filter(
                    VillageRecord.district_code == filters.district_code
                )
            if filters.subdistrict_name:
                query = query.filter(
                    VillageRecord.subdistrict_name == filters.subdistrict_name
                )
            if filters.subdistrict_code:
                query = query.filter(
                    VillageRecord.subdistrict_code == filters.subdistrict_code
                )
            if filters.village_code:
                query = query.filter(
                    VillageRecord.village_code == filters.village_code
                )
            if filters.area_name:
                query = query.filter(
                    VillageRecord.area_name.ilike(f"%{filters.area_name}%")
                )
            if filters.pincode:
                query = query.filter(
                    VillageRecord.pincode == filters.pincode
                )

            # Apply pagination
            query = query.limit(filters.limit).offset(filters.offset)

            results = query.all()
            return [record.to_dict() for record in results]

    def fuzzy_search_village(
        self,
        name: str,
        state: Optional[str] = None,
        limit: int = 5,
        threshold: float = 0.5,
    ) -> List[FuzzyMatch]:
        """
        Fuzzy match on area_name using pg_trgm similarity or rapidfuzz fallback.

        First attempts to use PostgreSQL pg_trgm extension for server-side
        fuzzy matching. If pg_trgm is not available, falls back to rapidfuzz
        library for client-side matching.

        Args:
            name: Village/area name to search for.
            state: Optional state name to narrow search scope.
            limit: Maximum number of results to return (default: 5).
            threshold: Minimum similarity score (0.0 to 1.0, default: 0.5).

        Returns:
            List of FuzzyMatch results sorted by score descending.
        """
        if not name or not name.strip():
            return []

        # Check cache
        cache_key = f"fuzzy:{name}:{state}:{limit}:{threshold}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("Fuzzy search cache hit for '%s'", name)
            return cached

        logger.info(
            "Fuzzy searching for village name='%s', state=%s, limit=%d",
            name,
            state,
            limit,
        )

        # Try pg_trgm first, fall back to rapidfuzz
        try:
            results = self._fuzzy_search_pg_trgm(name, state, limit, threshold)
        except Exception as e:
            logger.warning(
                "pg_trgm fuzzy search failed, falling back to rapidfuzz: %s", e
            )
            results = self._fuzzy_search_rapidfuzz(name, state, limit, threshold)

        # Cache results
        self._cache.set(cache_key, results, ttl=self.CACHE_TTL_FUZZY)
        return results

    def get_village_by_pincode(self, pincode: str) -> List[Dict[str, Any]]:
        """
        Get villages by pincode.

        Args:
            pincode: 6-digit Indian postal code.

        Returns:
            List of village records matching the pincode.

        Raises:
            ValueError: If pincode format is invalid.
        """
        if not pincode or not pincode.strip():
            raise ValueError("Pincode cannot be empty.")
        if not pincode.isdigit() or len(pincode) != 6:
            raise ValueError(
                f"Invalid pincode format: '{pincode}'. Must be a 6-digit string."
            )

        # Check cache
        cache_key = f"pincode:{pincode}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("Pincode cache hit for '%s'", pincode)
            return cached

        logger.info("Looking up villages for pincode='%s'", pincode)

        with self.db_manager.session_scope() as session:
            results = (
                session.query(VillageRecord)
                .filter(VillageRecord.pincode == pincode)
                .all()
            )
            villages = [record.to_dict() for record in results]

        # Cache results
        self._cache.set(cache_key, villages, ttl=self.CACHE_TTL_PINCODE)
        return villages

    def get_district_metrics(
        self, district: str, state: str
    ) -> DistrictMetrics:
        """
        Get village count and other metrics for a district.

        Args:
            district: District name.
            state: State name.

        Returns:
            DistrictMetrics with village count, subdistrict count, etc.

        Raises:
            ValueError: If district or state is empty.
        """
        if not district or not district.strip():
            raise ValueError("District name cannot be empty.")
        if not state or not state.strip():
            raise ValueError("State name cannot be empty.")

        # Check cache
        cache_key = f"district_metrics:{state}:{district}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("District metrics cache hit for '%s, %s'", district, state)
            return cached

        logger.info(
            "Getting district metrics for district='%s', state='%s'",
            district,
            state,
        )

        with self.db_manager.session_scope() as session:
            # Village count
            village_count = (
                session.query(func.count(VillageRecord.id))
                .filter(
                    VillageRecord.district_name == district,
                    VillageRecord.state_name == state,
                )
                .scalar()
            ) or 0

            # Subdistrict count
            subdistrict_count = (
                session.query(
                    func.count(func.distinct(VillageRecord.subdistrict_code))
                )
                .filter(
                    VillageRecord.district_name == district,
                    VillageRecord.state_name == state,
                )
                .scalar()
            ) or 0

            # Count of villages with pincode data
            has_pincode_count = (
                session.query(func.count(VillageRecord.id))
                .filter(
                    VillageRecord.district_name == district,
                    VillageRecord.state_name == state,
                    VillageRecord.pincode.isnot(None),
                )
                .scalar()
            ) or 0

            # Count of villages with coordinate data
            has_coordinates_count = (
                session.query(func.count(VillageRecord.id))
                .filter(
                    VillageRecord.district_name == district,
                    VillageRecord.state_name == state,
                    VillageRecord.latitude.isnot(None),
                    VillageRecord.longitude.isnot(None),
                )
                .scalar()
            ) or 0

        metrics = DistrictMetrics(
            district_name=district,
            state_name=state,
            village_count=village_count,
            subdistrict_count=subdistrict_count,
            has_pincode_count=has_pincode_count,
            has_coordinates_count=has_coordinates_count,
        )

        # Cache results
        self._cache.set(cache_key, metrics, ttl=self.CACHE_TTL_DISTRICT_METRICS)
        return metrics

    def aggregate_by_state(self, state: str) -> StateAggregation:
        """
        Get aggregated metrics for a state (district count, village count, etc.).

        Args:
            state: State name.

        Returns:
            StateAggregation with district count, subdistrict count,
            village count, and list of district names.

        Raises:
            ValueError: If state is empty.
        """
        if not state or not state.strip():
            raise ValueError("State name cannot be empty.")

        # Check cache
        cache_key = f"state_agg:{state}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("State aggregation cache hit for '%s'", state)
            return cached

        logger.info("Aggregating metrics for state='%s'", state)

        with self.db_manager.session_scope() as session:
            # Get state code
            state_code_result = (
                session.query(VillageRecord.state_code)
                .filter(VillageRecord.state_name == state)
                .first()
            )
            state_code = state_code_result[0] if state_code_result else ""

            # Village count
            village_count = (
                session.query(func.count(VillageRecord.id))
                .filter(VillageRecord.state_name == state)
                .scalar()
            ) or 0

            # District count
            district_count = (
                session.query(
                    func.count(func.distinct(VillageRecord.district_code))
                )
                .filter(VillageRecord.state_name == state)
                .scalar()
            ) or 0

            # Subdistrict count
            subdistrict_count = (
                session.query(
                    func.count(func.distinct(VillageRecord.subdistrict_code))
                )
                .filter(VillageRecord.state_name == state)
                .scalar()
            ) or 0

            # List of distinct district names
            district_rows = (
                session.query(func.distinct(VillageRecord.district_name))
                .filter(VillageRecord.state_name == state)
                .order_by(VillageRecord.district_name)
                .all()
            )
            districts = [row[0] for row in district_rows]

        aggregation = StateAggregation(
            state_name=state,
            state_code=state_code,
            district_count=district_count,
            subdistrict_count=subdistrict_count,
            village_count=village_count,
            districts=districts,
        )

        # Cache results
        self._cache.set(cache_key, aggregation, ttl=self.CACHE_TTL_STATE_AGGREGATION)
        return aggregation

    def get_geo_hierarchy(self, village_code: str) -> Optional[Dict[str, Any]]:
        """
        Get full geographic hierarchy for a village code.

        Returns the complete hierarchy: state → district → subdistrict → village.

        Args:
            village_code: Village code string.

        Returns:
            Dictionary with full hierarchy, or None if not found.

        Raises:
            ValueError: If village_code is empty.
        """
        if not village_code or not village_code.strip():
            raise ValueError("Village code cannot be empty.")

        logger.info("Getting geo hierarchy for village_code='%s'", village_code)

        with self.db_manager.session_scope() as session:
            record = (
                session.query(VillageRecord)
                .filter(VillageRecord.village_code == village_code)
                .first()
            )

            if record is None:
                return None

            return {
                "village_code": record.village_code,
                "area_name": record.area_name,
                "subdistrict_code": record.subdistrict_code,
                "subdistrict_name": record.subdistrict_name,
                "district_code": record.district_code,
                "district_name": record.district_name,
                "state_code": record.state_code,
                "state_name": record.state_name,
                "pincode": record.pincode,
                "latitude": record.latitude,
                "longitude": record.longitude,
            }

    # ------------------------------------------------------------------
    # Private helper methods
    # ------------------------------------------------------------------

    def _fuzzy_search_pg_trgm(
        self,
        name: str,
        state: Optional[str],
        limit: int,
        threshold: float,
    ) -> List[FuzzyMatch]:
        """
        Perform fuzzy search using PostgreSQL pg_trgm extension.

        Uses the similarity() function from pg_trgm for server-side
        trigram-based fuzzy matching on area_name.

        Args:
            name: Search term.
            state: Optional state filter.
            limit: Max results.
            threshold: Minimum similarity score.

        Returns:
            List of FuzzyMatch results.
        """
        with self.db_manager.session_scope() as session:
            # Build parameterized query using pg_trgm similarity
            similarity_col = func.similarity(VillageRecord.area_name, name)

            query = (
                session.query(VillageRecord, similarity_col.label("score"))
                .filter(similarity_col >= threshold)
            )

            if state:
                query = query.filter(VillageRecord.state_name == state)

            query = query.order_by(similarity_col.desc()).limit(limit)

            results = query.all()

            return [
                FuzzyMatch(
                    village=record.to_dict(),
                    score=round(float(score), 4),
                    matched_name=record.area_name,
                )
                for record, score in results
            ]

    def _fuzzy_search_rapidfuzz(
        self,
        name: str,
        state: Optional[str],
        limit: int,
        threshold: float,
    ) -> List[FuzzyMatch]:
        """
        Perform fuzzy search using rapidfuzz library (client-side fallback).

        Fetches candidate records from the database and applies rapidfuzz
        token_sort_ratio matching on the client side.

        Args:
            name: Search term.
            state: Optional state filter.
            limit: Max results.
            threshold: Minimum similarity score (0.0 to 1.0).

        Returns:
            List of FuzzyMatch results.
        """
        with self.db_manager.session_scope() as session:
            # Fetch candidates - use ILIKE for initial narrowing
            query = session.query(VillageRecord)

            if state:
                query = query.filter(VillageRecord.state_name == state)

            # Use first few characters for initial filtering to limit candidates
            if len(name) >= 3:
                prefix = name[:3]
                query = query.filter(
                    VillageRecord.area_name.ilike(f"%{prefix}%")
                )

            # Limit candidates to avoid loading entire table
            candidates = query.limit(5000).all()

        if not candidates:
            return []

        # Build choices dict: index -> area_name
        choices = {i: c.area_name for i, c in enumerate(candidates)}

        # Use rapidfuzz process.extract for efficient matching
        # threshold is 0-1 in our API but rapidfuzz uses 0-100
        matches = process.extract(
            name,
            choices,
            scorer=fuzz.token_sort_ratio,
            limit=limit,
            score_cutoff=threshold * 100,
        )

        results = []
        for matched_name, score, idx in matches:
            record = candidates[idx]
            results.append(
                FuzzyMatch(
                    village=record.to_dict(),
                    score=round(score / 100.0, 4),
                    matched_name=matched_name,
                )
            )

        # Sort by score descending
        results.sort(key=lambda m: m.score, reverse=True)
        return results
