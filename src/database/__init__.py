"""
Database module for PostgreSQL connection management, ORM models, and repository.

This module provides connection pooling, health checks, retry logic
for NeonDB PostgreSQL connections, SQLAlchemy ORM models, and the
VillageRepository for querying village data with fuzzy matching and caching.
"""

from src.database.connection import (
    DatabaseConnectionManager,
    get_db_manager,
    get_db_session,
)
from src.database.models import Base, VillageRecord
from src.database.repository import (
    DistrictMetrics,
    FuzzyMatch,
    StateAggregation,
    TTLCache,
    VillageFilters,
    VillageRepository,
)

__all__ = [
    "Base",
    "DatabaseConnectionManager",
    "DistrictMetrics",
    "FuzzyMatch",
    "StateAggregation",
    "TTLCache",
    "VillageFilters",
    "VillageRecord",
    "VillageRepository",
    "get_db_manager",
    "get_db_session",
]
