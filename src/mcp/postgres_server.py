"""
PostgreSQL MCP Server for India Geo SaaS Platform.

This module implements a Model Context Protocol (MCP) server that exposes
village data query tools for AI agents. It wraps the VillageRepository
methods as MCP tools with input validation, sanitization, and read-only
database access for security.

Tools exposed:
    - queryVillages: Flexible village querying with filters and pagination
    - fuzzySearchVillage: Fuzzy name matching for village lookups
    - getVillageByPincode: Lookup villages by 6-digit pincode
    - getDistrictMetrics: Get aggregated metrics for a district
    - aggregateByState: Get state-level aggregation metrics

Usage:
    Run as a standalone process:
        python -m src.mcp.postgres_server

    Or create programmatically:
        from src.mcp.postgres_server import create_mcp_server
        mcp = create_mcp_server()
"""

import logging
import re
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from mcp.server.fastmcp import FastMCP

from src.database.repository import (
    DistrictMetrics,
    FuzzyMatch,
    StateAggregation,
    VillageFilters,
    VillageRepository,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Input validation constants
# ---------------------------------------------------------------------------

# Maximum allowed values for pagination
MAX_LIMIT = 500
DEFAULT_LIMIT = 100
MAX_OFFSET = 100000

# Pincode format: exactly 6 digits
PINCODE_PATTERN = re.compile(r"^\d{6}$")

# Maximum string length for text inputs
MAX_STRING_LENGTH = 200

# Minimum fuzzy search threshold
MIN_THRESHOLD = 0.0
MAX_THRESHOLD = 1.0
DEFAULT_THRESHOLD = 0.5

# Maximum fuzzy search results
MAX_FUZZY_LIMIT = 20
DEFAULT_FUZZY_LIMIT = 5


# ---------------------------------------------------------------------------
# Input sanitization helpers
# ---------------------------------------------------------------------------


def _sanitize_string(value: Optional[str], field_name: str) -> Optional[str]:
    """
    Sanitize a string input by stripping whitespace and validating length.

    Args:
        value: Input string to sanitize.
        field_name: Name of the field (for error messages).

    Returns:
        Sanitized string or None if input is None/empty.

    Raises:
        ValueError: If string exceeds maximum length.
    """
    if value is None:
        return None
    value = str(value).strip()
    if not value:
        return None
    if len(value) > MAX_STRING_LENGTH:
        raise ValueError(
            f"{field_name} exceeds maximum length of {MAX_STRING_LENGTH} characters."
        )
    return value


def _validate_limit(limit: Optional[int]) -> int:
    """
    Validate and constrain the limit parameter.

    Args:
        limit: Requested limit value.

    Returns:
        Validated limit value within allowed bounds.
    """
    if limit is None:
        return DEFAULT_LIMIT
    limit = int(limit)
    if limit < 1:
        return 1
    if limit > MAX_LIMIT:
        return MAX_LIMIT
    return limit


def _validate_offset(offset: Optional[int]) -> int:
    """
    Validate and constrain the offset parameter.

    Args:
        offset: Requested offset value.

    Returns:
        Validated offset value within allowed bounds.
    """
    if offset is None:
        return 0
    offset = int(offset)
    if offset < 0:
        return 0
    if offset > MAX_OFFSET:
        return MAX_OFFSET
    return offset


def _validate_pincode(pincode: str) -> str:
    """
    Validate pincode format (must be exactly 6 digits).

    Args:
        pincode: Pincode string to validate.

    Returns:
        Validated pincode string.

    Raises:
        ValueError: If pincode format is invalid.
    """
    pincode = str(pincode).strip()
    if not PINCODE_PATTERN.match(pincode):
        raise ValueError(
            f"Invalid pincode format: '{pincode}'. Must be exactly 6 digits."
        )
    return pincode


def _validate_threshold(threshold: Optional[float]) -> float:
    """
    Validate fuzzy search threshold (must be between 0.0 and 1.0).

    Args:
        threshold: Threshold value to validate.

    Returns:
        Validated threshold value.
    """
    if threshold is None:
        return DEFAULT_THRESHOLD
    threshold = float(threshold)
    if threshold < MIN_THRESHOLD:
        return MIN_THRESHOLD
    if threshold > MAX_THRESHOLD:
        return MAX_THRESHOLD
    return threshold


# ---------------------------------------------------------------------------
# MCP Server creation
# ---------------------------------------------------------------------------


def create_mcp_server(repository: Optional[VillageRepository] = None) -> FastMCP:
    """
    Create and configure the PostgreSQL MCP server.

    Creates a FastMCP server instance with all village data query tools
    registered. The server uses read-only database access through the
    VillageRepository.

    Args:
        repository: Optional VillageRepository instance. If None, creates
            a new one using the default database connection.

    Returns:
        Configured FastMCP server instance ready to run.
    """
    mcp = FastMCP(
        "India Geo SaaS - PostgreSQL MCP Server",
        instructions=(
            "This MCP server provides read-only access to India's village "
            "geographic database containing 619,253+ records. Use the tools "
            "to query villages by filters, perform fuzzy name searches, "
            "lookup by pincode, get district metrics, and aggregate by state."
        ),
    )

    # Lazy-initialize repository to avoid connecting at import time
    _repo_holder: Dict[str, Optional[VillageRepository]] = {"instance": repository}

    def _get_repository() -> VillageRepository:
        """Get or create the VillageRepository instance."""
        if _repo_holder["instance"] is None:
            _repo_holder["instance"] = VillageRepository()
        return _repo_holder["instance"]

    # ------------------------------------------------------------------
    # Tool: queryVillages
    # ------------------------------------------------------------------

    @mcp.tool()
    def queryVillages(
        state_name: Optional[str] = None,
        state_code: Optional[str] = None,
        district_name: Optional[str] = None,
        district_code: Optional[str] = None,
        subdistrict_name: Optional[str] = None,
        subdistrict_code: Optional[str] = None,
        village_code: Optional[str] = None,
        area_name: Optional[str] = None,
        pincode: Optional[str] = None,
        limit: Optional[int] = 100,
        offset: Optional[int] = 0,
    ) -> Dict[str, Any]:
        """Query villages with flexible filters and pagination.

        Search the village database using any combination of filters.
        All filters are optional and combined with AND logic when multiple
        are provided. Results are paginated.

        Args:
            state_name: Filter by state name (e.g., "Himachal Pradesh").
            state_code: Filter by state code (e.g., "02").
            district_name: Filter by district name (e.g., "Chamba").
            district_code: Filter by district code (e.g., "023").
            subdistrict_name: Filter by sub-district name.
            subdistrict_code: Filter by sub-district code.
            village_code: Filter by village code.
            area_name: Filter by area/village name (partial match supported).
            pincode: Filter by 6-digit pincode.
            limit: Maximum number of results (1-500, default: 100).
            offset: Number of results to skip (default: 0).

        Returns:
            Dictionary with 'villages' list and 'count' of results returned.
        """
        logger.info("MCP tool queryVillages called")

        try:
            # Validate and sanitize inputs
            filters = VillageFilters(
                state_name=_sanitize_string(state_name, "state_name"),
                state_code=_sanitize_string(state_code, "state_code"),
                district_name=_sanitize_string(district_name, "district_name"),
                district_code=_sanitize_string(district_code, "district_code"),
                subdistrict_name=_sanitize_string(subdistrict_name, "subdistrict_name"),
                subdistrict_code=_sanitize_string(subdistrict_code, "subdistrict_code"),
                village_code=_sanitize_string(village_code, "village_code"),
                area_name=_sanitize_string(area_name, "area_name"),
                pincode=_sanitize_string(pincode, "pincode"),
                limit=_validate_limit(limit),
                offset=_validate_offset(offset),
            )

            # Validate pincode format if provided
            if filters.pincode:
                filters.pincode = _validate_pincode(filters.pincode)

            repo = _get_repository()
            results = repo.query_villages(filters)

            return {
                "villages": results,
                "count": len(results),
                "limit": filters.limit,
                "offset": filters.offset,
            }

        except ValueError as e:
            logger.warning("Validation error in queryVillages: %s", e)
            return {"error": str(e), "villages": [], "count": 0}
        except Exception as e:
            logger.error("Error in queryVillages: %s", e, exc_info=True)
            return {"error": f"Database query failed: {str(e)}", "villages": [], "count": 0}

    # ------------------------------------------------------------------
    # Tool: fuzzySearchVillage
    # ------------------------------------------------------------------

    @mcp.tool()
    def fuzzySearchVillage(
        name: str,
        state: Optional[str] = None,
        limit: Optional[int] = 5,
        threshold: Optional[float] = 0.5,
    ) -> Dict[str, Any]:
        """Fuzzy search for villages by name with optional state filter.

        Performs fuzzy matching on village/area names using trigram similarity.
        Useful for finding villages when the exact spelling is unknown or
        when handling spelling variations in user input.

        Args:
            name: Village or area name to search for (required).
            state: Optional state name to narrow the search scope.
            limit: Maximum number of results (1-20, default: 5).
            threshold: Minimum similarity score 0.0-1.0 (default: 0.5).

        Returns:
            Dictionary with 'matches' list containing village records and
            similarity scores, plus 'count' of matches found.
        """
        logger.info("MCP tool fuzzySearchVillage called with name='%s'", name)

        try:
            # Validate required parameter
            sanitized_name = _sanitize_string(name, "name")
            if not sanitized_name:
                return {
                    "error": "Parameter 'name' is required and cannot be empty.",
                    "matches": [],
                    "count": 0,
                }

            # Validate optional parameters
            sanitized_state = _sanitize_string(state, "state")
            validated_limit = min(max(int(limit or DEFAULT_FUZZY_LIMIT), 1), MAX_FUZZY_LIMIT)
            validated_threshold = _validate_threshold(threshold)

            repo = _get_repository()
            results = repo.fuzzy_search_village(
                name=sanitized_name,
                state=sanitized_state,
                limit=validated_limit,
                threshold=validated_threshold,
            )

            # Convert FuzzyMatch dataclass instances to dicts
            matches = [
                {
                    "village": match.village,
                    "score": match.score,
                    "matched_name": match.matched_name,
                }
                for match in results
            ]

            return {
                "matches": matches,
                "count": len(matches),
                "search_name": sanitized_name,
                "state_filter": sanitized_state,
                "threshold": validated_threshold,
            }

        except ValueError as e:
            logger.warning("Validation error in fuzzySearchVillage: %s", e)
            return {"error": str(e), "matches": [], "count": 0}
        except Exception as e:
            logger.error("Error in fuzzySearchVillage: %s", e, exc_info=True)
            return {"error": f"Fuzzy search failed: {str(e)}", "matches": [], "count": 0}

    # ------------------------------------------------------------------
    # Tool: getVillageByPincode
    # ------------------------------------------------------------------

    @mcp.tool()
    def getVillageByPincode(pincode: str) -> Dict[str, Any]:
        """Get all villages associated with a specific pincode.

        Looks up villages by their 6-digit Indian postal code. Returns all
        village records that share the given pincode.

        Args:
            pincode: 6-digit Indian postal code (e.g., "171001").

        Returns:
            Dictionary with 'villages' list and 'count' of villages found.
        """
        logger.info("MCP tool getVillageByPincode called with pincode='%s'", pincode)

        try:
            # Validate pincode
            validated_pincode = _validate_pincode(pincode)

            repo = _get_repository()
            results = repo.get_village_by_pincode(validated_pincode)

            return {
                "villages": results,
                "count": len(results),
                "pincode": validated_pincode,
            }

        except ValueError as e:
            logger.warning("Validation error in getVillageByPincode: %s", e)
            return {"error": str(e), "villages": [], "count": 0}
        except Exception as e:
            logger.error("Error in getVillageByPincode: %s", e, exc_info=True)
            return {"error": f"Pincode lookup failed: {str(e)}", "villages": [], "count": 0}

    # ------------------------------------------------------------------
    # Tool: getDistrictMetrics
    # ------------------------------------------------------------------

    @mcp.tool()
    def getDistrictMetrics(district: str, state: str) -> Dict[str, Any]:
        """Get aggregated metrics for a specific district.

        Returns village count, subdistrict count, and data coverage metrics
        for the specified district within a state.

        Args:
            district: District name (e.g., "Chamba").
            state: State name (e.g., "Himachal Pradesh").

        Returns:
            Dictionary with district metrics including village_count,
            subdistrict_count, has_pincode_count, and has_coordinates_count.
        """
        logger.info(
            "MCP tool getDistrictMetrics called with district='%s', state='%s'",
            district,
            state,
        )

        try:
            # Validate required parameters
            sanitized_district = _sanitize_string(district, "district")
            sanitized_state = _sanitize_string(state, "state")

            if not sanitized_district:
                return {"error": "Parameter 'district' is required and cannot be empty."}
            if not sanitized_state:
                return {"error": "Parameter 'state' is required and cannot be empty."}

            repo = _get_repository()
            metrics = repo.get_district_metrics(
                district=sanitized_district,
                state=sanitized_state,
            )

            return {
                "district_name": metrics.district_name,
                "state_name": metrics.state_name,
                "village_count": metrics.village_count,
                "subdistrict_count": metrics.subdistrict_count,
                "has_pincode_count": metrics.has_pincode_count,
                "has_coordinates_count": metrics.has_coordinates_count,
            }

        except ValueError as e:
            logger.warning("Validation error in getDistrictMetrics: %s", e)
            return {"error": str(e)}
        except Exception as e:
            logger.error("Error in getDistrictMetrics: %s", e, exc_info=True)
            return {"error": f"District metrics query failed: {str(e)}"}

    # ------------------------------------------------------------------
    # Tool: aggregateByState
    # ------------------------------------------------------------------

    @mcp.tool()
    def aggregateByState(state: str) -> Dict[str, Any]:
        """Get aggregated metrics for an entire state.

        Returns district count, subdistrict count, village count, and a
        list of all district names within the specified state.

        Args:
            state: State name (e.g., "Himachal Pradesh").

        Returns:
            Dictionary with state-level aggregation including district_count,
            subdistrict_count, village_count, and districts list.
        """
        logger.info("MCP tool aggregateByState called with state='%s'", state)

        try:
            # Validate required parameter
            sanitized_state = _sanitize_string(state, "state")

            if not sanitized_state:
                return {"error": "Parameter 'state' is required and cannot be empty."}

            repo = _get_repository()
            aggregation = repo.aggregate_by_state(state=sanitized_state)

            return {
                "state_name": aggregation.state_name,
                "state_code": aggregation.state_code,
                "district_count": aggregation.district_count,
                "subdistrict_count": aggregation.subdistrict_count,
                "village_count": aggregation.village_count,
                "districts": aggregation.districts,
            }

        except ValueError as e:
            logger.warning("Validation error in aggregateByState: %s", e)
            return {"error": str(e)}
        except Exception as e:
            logger.error("Error in aggregateByState: %s", e, exc_info=True)
            return {"error": f"State aggregation query failed: {str(e)}"}

    return mcp


# ---------------------------------------------------------------------------
# Standalone entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    logger.info("Starting PostgreSQL MCP Server...")
    mcp_server = create_mcp_server()
    mcp_server.run()
