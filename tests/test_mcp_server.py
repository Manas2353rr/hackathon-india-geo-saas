"""
Unit tests for the PostgreSQL MCP Server.

Tests input validation, sanitization, tool registration, and tool execution
with mocked VillageRepository to avoid database dependencies.
"""

import asyncio
from dataclasses import dataclass
from unittest.mock import MagicMock, patch

import pytest

from src.mcp.postgres_server import (
    MAX_LIMIT,
    MAX_OFFSET,
    MAX_STRING_LENGTH,
    _sanitize_string,
    _validate_limit,
    _validate_offset,
    _validate_pincode,
    _validate_threshold,
    create_mcp_server,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_repository():
    """Create a mock VillageRepository."""
    repo = MagicMock()
    repo.query_villages.return_value = [
        {
            "id": 1,
            "state_code": "02",
            "state_name": "Himachal Pradesh",
            "district_code": "023",
            "district_name": "Chamba",
            "subdistrict_code": "00083",
            "subdistrict_name": "Pangi",
            "village_code": "006673",
            "area_name": "TestVillage",
            "pincode": None,
            "latitude": None,
            "longitude": None,
        }
    ]
    repo.fuzzy_search_village.return_value = []
    repo.get_village_by_pincode.return_value = []
    repo.get_district_metrics.return_value = MagicMock(
        district_name="Chamba",
        state_name="Himachal Pradesh",
        village_count=150,
        subdistrict_count=8,
        has_pincode_count=50,
        has_coordinates_count=30,
    )
    repo.aggregate_by_state.return_value = MagicMock(
        state_name="Himachal Pradesh",
        state_code="02",
        district_count=12,
        subdistrict_count=77,
        village_count=20000,
        districts=["Chamba", "Kangra", "Shimla"],
    )
    return repo


@pytest.fixture
def mcp_server(mock_repository):
    """Create an MCP server with mock repository."""
    return create_mcp_server(repository=mock_repository)


# ---------------------------------------------------------------------------
# Input validation tests
# ---------------------------------------------------------------------------


class TestSanitizeString:
    """Tests for _sanitize_string helper."""

    def test_none_returns_none(self):
        assert _sanitize_string(None, "test") is None

    def test_empty_string_returns_none(self):
        assert _sanitize_string("", "test") is None

    def test_whitespace_only_returns_none(self):
        assert _sanitize_string("   ", "test") is None

    def test_strips_whitespace(self):
        assert _sanitize_string("  hello  ", "test") == "hello"

    def test_valid_string_passes(self):
        assert _sanitize_string("Himachal Pradesh", "test") == "Himachal Pradesh"

    def test_exceeds_max_length_raises(self):
        long_string = "a" * (MAX_STRING_LENGTH + 1)
        with pytest.raises(ValueError, match="exceeds maximum length"):
            _sanitize_string(long_string, "test_field")

    def test_at_max_length_passes(self):
        exact_string = "a" * MAX_STRING_LENGTH
        assert _sanitize_string(exact_string, "test") == exact_string


class TestValidateLimit:
    """Tests for _validate_limit helper."""

    def test_none_returns_default(self):
        assert _validate_limit(None) == 100

    def test_valid_limit(self):
        assert _validate_limit(50) == 50

    def test_zero_returns_one(self):
        assert _validate_limit(0) == 1

    def test_negative_returns_one(self):
        assert _validate_limit(-5) == 1

    def test_exceeds_max_returns_max(self):
        assert _validate_limit(1000) == MAX_LIMIT


class TestValidateOffset:
    """Tests for _validate_offset helper."""

    def test_none_returns_zero(self):
        assert _validate_offset(None) == 0

    def test_valid_offset(self):
        assert _validate_offset(50) == 50

    def test_negative_returns_zero(self):
        assert _validate_offset(-10) == 0

    def test_exceeds_max_returns_max(self):
        assert _validate_offset(200000) == MAX_OFFSET


class TestValidatePincode:
    """Tests for _validate_pincode helper."""

    def test_valid_pincode(self):
        assert _validate_pincode("171001") == "171001"

    def test_valid_pincode_with_whitespace(self):
        assert _validate_pincode(" 171001 ") == "171001"

    def test_invalid_pincode_letters(self):
        with pytest.raises(ValueError, match="Invalid pincode format"):
            _validate_pincode("abc123")

    def test_invalid_pincode_too_short(self):
        with pytest.raises(ValueError, match="Invalid pincode format"):
            _validate_pincode("12345")

    def test_invalid_pincode_too_long(self):
        with pytest.raises(ValueError, match="Invalid pincode format"):
            _validate_pincode("1234567")

    def test_invalid_pincode_empty(self):
        with pytest.raises(ValueError, match="Invalid pincode format"):
            _validate_pincode("")


class TestValidateThreshold:
    """Tests for _validate_threshold helper."""

    def test_none_returns_default(self):
        assert _validate_threshold(None) == 0.5

    def test_valid_threshold(self):
        assert _validate_threshold(0.7) == 0.7

    def test_below_min_returns_min(self):
        assert _validate_threshold(-0.5) == 0.0

    def test_above_max_returns_max(self):
        assert _validate_threshold(1.5) == 1.0

    def test_boundary_zero(self):
        assert _validate_threshold(0.0) == 0.0

    def test_boundary_one(self):
        assert _validate_threshold(1.0) == 1.0


# ---------------------------------------------------------------------------
# MCP Server creation tests
# ---------------------------------------------------------------------------


class TestMCPServerCreation:
    """Tests for MCP server creation and tool registration."""

    def test_server_creates_successfully(self, mcp_server):
        assert mcp_server is not None
        assert mcp_server.name == "India Geo SaaS - PostgreSQL MCP Server"

    @pytest.mark.asyncio
    async def test_all_tools_registered(self, mcp_server):
        tools = await mcp_server.list_tools()
        tool_names = [t.name for t in tools]
        assert "queryVillages" in tool_names
        assert "fuzzySearchVillage" in tool_names
        assert "getVillageByPincode" in tool_names
        assert "getDistrictMetrics" in tool_names
        assert "aggregateByState" in tool_names
        assert len(tools) == 5


# ---------------------------------------------------------------------------
# Tool execution tests
# ---------------------------------------------------------------------------


class TestQueryVillagesTool:
    """Tests for the queryVillages MCP tool."""

    @pytest.mark.asyncio
    async def test_query_with_state_filter(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "queryVillages", {"state_name": "Himachal Pradesh", "limit": 10}
        )
        mock_repository.query_villages.assert_called_once()
        # Result is a tuple (content_list, metadata)
        assert result is not None

    @pytest.mark.asyncio
    async def test_query_with_no_filters(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool("queryVillages", {})
        mock_repository.query_villages.assert_called_once()

    @pytest.mark.asyncio
    async def test_query_with_invalid_pincode(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "queryVillages", {"pincode": "invalid"}
        )
        # Should return error, not call repository
        mock_repository.query_villages.assert_not_called()


class TestFuzzySearchVillageTool:
    """Tests for the fuzzySearchVillage MCP tool."""

    @pytest.mark.asyncio
    async def test_fuzzy_search_valid(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "fuzzySearchVillage", {"name": "Shimla", "state": "Himachal Pradesh"}
        )
        mock_repository.fuzzy_search_village.assert_called_once()

    @pytest.mark.asyncio
    async def test_fuzzy_search_empty_name(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "fuzzySearchVillage", {"name": ""}
        )
        # Should return error without calling repository
        mock_repository.fuzzy_search_village.assert_not_called()


class TestGetVillageByPincodeTool:
    """Tests for the getVillageByPincode MCP tool."""

    @pytest.mark.asyncio
    async def test_valid_pincode(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "getVillageByPincode", {"pincode": "171001"}
        )
        mock_repository.get_village_by_pincode.assert_called_once_with("171001")

    @pytest.mark.asyncio
    async def test_invalid_pincode_format(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "getVillageByPincode", {"pincode": "abc"}
        )
        mock_repository.get_village_by_pincode.assert_not_called()


class TestGetDistrictMetricsTool:
    """Tests for the getDistrictMetrics MCP tool."""

    @pytest.mark.asyncio
    async def test_valid_district_metrics(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "getDistrictMetrics",
            {"district": "Chamba", "state": "Himachal Pradesh"},
        )
        mock_repository.get_district_metrics.assert_called_once_with(
            district="Chamba", state="Himachal Pradesh"
        )

    @pytest.mark.asyncio
    async def test_empty_district_returns_error(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "getDistrictMetrics", {"district": "", "state": "Himachal Pradesh"}
        )
        mock_repository.get_district_metrics.assert_not_called()

    @pytest.mark.asyncio
    async def test_empty_state_returns_error(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "getDistrictMetrics", {"district": "Chamba", "state": ""}
        )
        mock_repository.get_district_metrics.assert_not_called()


class TestAggregateByStateTool:
    """Tests for the aggregateByState MCP tool."""

    @pytest.mark.asyncio
    async def test_valid_state_aggregation(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "aggregateByState", {"state": "Himachal Pradesh"}
        )
        mock_repository.aggregate_by_state.assert_called_once_with(
            state="Himachal Pradesh"
        )

    @pytest.mark.asyncio
    async def test_empty_state_returns_error(self, mcp_server, mock_repository):
        result = await mcp_server.call_tool(
            "aggregateByState", {"state": ""}
        )
        mock_repository.aggregate_by_state.assert_not_called()
