"""
Village repository — queries NeonDB for village data.
"""

import logging
from typing import Any, Dict, List, Optional

from backend.database import get_db

logger = logging.getLogger(__name__)


class VillageRepository:
    """Query layer for the villages table."""

    def __init__(self):
        self.db = get_db()

    def query_villages(
        self,
        state_name: Optional[str] = None,
        district_name: Optional[str] = None,
        subdistrict_name: Optional[str] = None,
        village_code: Optional[str] = None,
        area_name: Optional[str] = None,
        pincode: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Flexible village query with filters."""
        conditions = []
        params = []
        idx = 1

        if state_name:
            conditions.append(f"state_name = ${idx}")
            params.append(state_name)
            idx += 1
        if district_name:
            conditions.append(f"district_name = ${idx}")
            params.append(district_name)
            idx += 1
        if subdistrict_name:
            conditions.append(f"subdistrict_name = ${idx}")
            params.append(subdistrict_name)
            idx += 1
        if village_code:
            conditions.append(f"village_code = ${idx}")
            params.append(village_code)
            idx += 1
        if area_name:
            conditions.append(f"area_name ILIKE ${idx}")
            params.append(f"%{area_name}%")
            idx += 1
        if pincode:
            conditions.append(f"pincode = ${idx}")
            params.append(pincode)
            idx += 1

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT * FROM villages {where} LIMIT ${idx} OFFSET ${idx+1};"
        params.extend([limit, offset])

        return self.db.fetch_all(query, params)

    def fuzzy_search(
        self,
        name: str,
        state: Optional[str] = None,
        limit: int = 5,
        threshold: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """Fuzzy search village by name using pg_trgm."""
        if state:
            query = (
                "SELECT *, similarity(area_name, $1) AS score "
                "FROM villages "
                "WHERE similarity(area_name, $1) > $2 AND state_name = $3 "
                "ORDER BY score DESC LIMIT $4;"
            )
            params = [name, threshold, state, limit]
        else:
            query = (
                "SELECT *, similarity(area_name, $1) AS score "
                "FROM villages "
                "WHERE similarity(area_name, $1) > $2 "
                "ORDER BY score DESC LIMIT $3;"
            )
            params = [name, threshold, limit]

        return self.db.fetch_all(query, params)

    def get_by_pincode(self, pincode: str) -> List[Dict[str, Any]]:
        """Get all villages for a pincode."""
        return self.db.fetch_all(
            "SELECT * FROM villages WHERE pincode = $1;", [pincode]
        )

    def get_district_metrics(self, district: str, state: str) -> Dict[str, Any]:
        """Get aggregated metrics for a district."""
        result = self.db.fetch_one(
            """
            SELECT
                COUNT(*) AS village_count,
                COUNT(DISTINCT subdistrict_code) AS subdistrict_count,
                COUNT(pincode) AS has_pincode_count,
                COUNT(latitude) AS has_coordinates_count
            FROM villages
            WHERE district_name = $1 AND state_name = $2;
            """,
            [district, state],
        )
        return result or {
            "village_count": 0,
            "subdistrict_count": 0,
            "has_pincode_count": 0,
            "has_coordinates_count": 0,
        }

    def aggregate_by_state(self, state: str) -> Dict[str, Any]:
        """Get state-level aggregation."""
        result = self.db.fetch_one(
            """
            SELECT
                COUNT(*) AS village_count,
                COUNT(DISTINCT district_code) AS district_count,
                COUNT(DISTINCT subdistrict_code) AS subdistrict_count
            FROM villages
            WHERE state_name = $1;
            """,
            [state],
        )
        districts = self.db.fetch_all(
            "SELECT DISTINCT district_name FROM villages WHERE state_name = $1 ORDER BY district_name;",
            [state],
        )
        data = result or {"village_count": 0, "district_count": 0, "subdistrict_count": 0}
        data["districts"] = [d["district_name"] for d in districts]
        data["state_name"] = state
        return data


# Singleton
_repo: Optional[VillageRepository] = None


def get_repository() -> VillageRepository:
    global _repo
    if _repo is None:
        _repo = VillageRepository()
    return _repo
