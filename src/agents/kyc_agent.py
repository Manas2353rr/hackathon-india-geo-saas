"""
KYC Address Validation Agent using AWS Strands Agents SDK.

This module implements the KYCAddressAgent class that leverages Amazon Bedrock's
Claude Sonnet 4.6 model via the Strands Agents SDK for RBI-compliant address
validation. It provides fuzzy matching, confidence scoring, pincode resolution,
and RBI zone classification for Indian addresses.

The agent uses the PostgreSQL MCP server as a tool for database access and
integrates with LangFuse for observability tracing.
"""

import logging
from typing import List, Optional

from rapidfuzz import fuzz, process
from strands import Agent
from strands.models.bedrock import BedrockModel

from config.settings import get_settings
from src.database.repository import VillageRepository, FuzzyMatch, VillageFilters
from src.models.address import AddressInput, ValidationResult, VillageMatch
from src.models.enums import RBIZoneType
from src.observability.tracing import (
    TraceContext,
    trace_agent_invocation,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# RBI Zone Classification Constants
# ---------------------------------------------------------------------------

# Population thresholds for RBI zone classification
# Based on RBI's classification of centres for banking regulation
RBI_ZONE_METRO_DISTRICTS = frozenset([
    # Major metro districts (population > 1,000,000)
    "Mumbai", "Mumbai Suburban", "Delhi", "Bengaluru Urban", "Bangalore Urban",
    "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad",
    "Surat", "Jaipur", "Lucknow", "Kanpur Nagar", "Nagpur",
    "Indore", "Thane", "Bhopal", "Patna", "Vadodara",
    "Ghaziabad", "Ludhiana", "Agra", "Nashik", "Faridabad",
    "Meerut", "Rajkot", "Varanasi", "Srinagar", "Aurangabad",
    "Dhanbad", "Amritsar", "Allahabad", "Ranchi", "Howrah",
    "Coimbatore", "Visakhapatnam", "Jodhpur", "Madurai", "Raipur",
])

RBI_ZONE_URBAN_DISTRICTS = frozenset([
    # Urban districts (population 100,000 - 1,000,000)
    "Dehradun", "Gorakhpur", "Aligarh", "Jalandhar", "Kota",
    "Guwahati", "Chandigarh", "Thiruvananthapuram", "Tiruchirappalli",
    "Bareilly", "Moradabad", "Mysuru", "Mysore", "Gwalior",
    "Jabalpur", "Salem", "Warangal", "Guntur", "Bhiwandi",
    "Saharanpur", "Bikaner", "Amravati", "Noida", "Jamshedpur",
    "Bhilai", "Cuttack", "Firozabad", "Kochi", "Nellore",
    "Bhavnagar", "Jammu", "Udaipur", "Ajmer", "Siliguri",
    "Jhansi", "Ujjain", "Mangalore", "Erode", "Belgaum",
    "Ambattur", "Tirunelveli", "Malegaon", "Shimoga", "Davangere",
])

# Districts not in metro or urban lists are classified based on village count
# in the district: >= 500 villages = semi-urban, < 500 = rural
SEMI_URBAN_VILLAGE_THRESHOLD = 500


# ---------------------------------------------------------------------------
# KYC Address Validation Agent
# ---------------------------------------------------------------------------


class KYCAddressAgent:
    """
    KYC Address Validation Agent powered by AWS Strands Agents SDK.

    Uses Amazon Bedrock's Claude Sonnet 4.6 model for intelligent address
    validation with fuzzy matching, confidence scoring, and RBI zone
    classification. Integrates with the PostgreSQL MCP server for database
    access and LangFuse for observability.

    Attributes:
        agent: Strands Agent instance configured with Bedrock model.
        repository: VillageRepository for direct database queries.
        settings: Application settings.

    Example:
        >>> agent = KYCAddressAgent()
        >>> result = agent.validate_address(AddressInput(
        ...     village="Pangi",
        ...     state="Himachal Pradesh",
        ...     district="Chamba"
        ... ))
        >>> print(result.is_valid, result.confidence)
        True 0.95
    """

    # System prompt for the KYC agent
    SYSTEM_PROMPT = """You are a KYC Address Validation Agent for the India Geo SaaS Platform.
Your role is to validate Indian addresses against a comprehensive database of 619,253+ village records.

Your capabilities:
1. Resolve pincodes to their geographic hierarchy (village → sub-district → district → state)
2. Fuzzy match village names to handle spelling variations common in Indian addresses
3. Calculate confidence scores for address matches
4. Classify locations by RBI zone (rural, semi-urban, urban, metro)

When validating an address:
- First try exact matching on village name and state
- If no exact match, use fuzzy matching with the PostgreSQL MCP tools
- Consider pincode, district, and sub-district for disambiguation
- Return confidence scores based on match quality
- Always tag the RBI zone classification

Important rules:
- Confidence >= 0.7 means the address is valid
- Return up to 5 alternative matches sorted by confidence
- Handle common transliteration variations (e.g., "pur" vs "pura", "nagar" vs "nagara")
- Consider state context to narrow down matches
- Flag ambiguous results when multiple high-confidence matches exist
"""

    def __init__(
        self,
        repository: Optional[VillageRepository] = None,
        settings=None,
    ):
        """
        Initialize the KYC Address Validation Agent.

        Args:
            repository: Optional VillageRepository instance. If None, creates
                a new one using the default database connection.
            settings: Optional settings instance. If None, loads from environment.
        """
        self._settings = settings or get_settings()
        self._repository = repository or VillageRepository()

        # Initialize Bedrock model via Strands SDK
        self._model = BedrockModel(
            model_id=self._settings.bedrock_kyc_model,
            region_name=self._settings.aws_region,
            timeout=self._settings.bedrock_agent_timeout,
        )

        # Initialize Strands Agent with system prompt and MCP tools
        self._agent = Agent(
            model=self._model,
            system_prompt=self.SYSTEM_PROMPT,
            tools=[self._mcp_query_villages, self._mcp_fuzzy_search],
        )

        logger.info(
            "KYCAddressAgent initialized with model=%s, region=%s, timeout=%ds",
            self._settings.bedrock_kyc_model,
            self._settings.aws_region,
            self._settings.bedrock_agent_timeout,
        )

    @property
    def agent(self) -> Agent:
        """Get the underlying Strands Agent instance."""
        return self._agent

    @property
    def repository(self) -> VillageRepository:
        """Get the VillageRepository instance."""
        return self._repository

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    @trace_agent_invocation(
        agent_name="KYC Address Validation Agent",
        model="claude-sonnet-4-6",
    )
    def validate_address(self, address: AddressInput) -> ValidationResult:
        """
        Validate an Indian address for KYC compliance.

        Performs fuzzy matching against the village database, calculates
        confidence scores, and returns validation results with RBI zone
        classification.

        Args:
            address: AddressInput with village name, state, and optional
                pincode/district/subdistrict.

        Returns:
            ValidationResult with is_valid flag, confidence score,
            matched village, alternatives, and RBI zone.
        """
        logger.info(
            "Validating address: village='%s', state='%s', pincode=%s, district=%s",
            address.village,
            address.state,
            address.pincode,
            address.district,
        )

        with TraceContext(
            name="kyc_validate_address",
            metadata={
                "village": address.village,
                "state": address.state,
                "pincode": address.pincode,
                "district": address.district,
            },
            tags=["kyc", "address_validation"],
        ):
            # Step 1: Attempt fuzzy matching on village name
            matches = self.fuzzy_match_village(
                village_name=address.village,
                state=address.state,
            )

            # Step 2: If pincode provided, cross-reference with pincode data
            if address.pincode:
                matches = self._refine_matches_by_pincode(matches, address.pincode)

            # Step 3: If district provided, boost matches in that district
            if address.district:
                matches = self._refine_matches_by_district(matches, address.district)

            # Step 4: Build validation result
            if not matches:
                return ValidationResult(
                    is_valid=False,
                    confidence=0.0,
                    matched_village=None,
                    alternative_matches=[],
                    rbi_zone=None,
                    validation_errors=["No matching village found in database."],
                )

            # Best match is the first one (highest confidence)
            best_match = matches[0]
            confidence = self.get_confidence_score(best_match)

            # Convert to VillageMatch models
            village_matches = self._to_village_matches(matches)
            best_village_match = village_matches[0] if village_matches else None
            alternatives = village_matches[1:5]  # Up to 5 alternatives

            # Determine RBI zone for the best match
            rbi_zone = None
            if best_village_match:
                rbi_zone = self.tag_rbi_zone(best_village_match.district_name)

            is_valid = confidence >= 0.7

            result = ValidationResult(
                is_valid=is_valid,
                confidence=confidence,
                matched_village=best_village_match,
                alternative_matches=alternatives,
                rbi_zone=rbi_zone,
                validation_errors=[],
            )

            logger.info(
                "Address validation complete: is_valid=%s, confidence=%.4f, "
                "matches_found=%d",
                is_valid,
                confidence,
                len(matches),
            )

            return result

    @trace_agent_invocation(
        agent_name="KYC Address Validation Agent",
        model="claude-sonnet-4-6",
    )
    def resolve_pincode(self, pincode: str) -> dict:
        """
        Resolve a pincode to its geographic hierarchy.

        Returns the full hierarchy: pincode → villages → sub-district →
        district → state with coordinates.

        Args:
            pincode: 6-digit Indian postal code.

        Returns:
            Dictionary with geographic hierarchy information.

        Raises:
            ValueError: If pincode format is invalid.
        """
        logger.info("Resolving pincode='%s'", pincode)

        with TraceContext(
            name="kyc_resolve_pincode",
            metadata={"pincode": pincode},
            tags=["kyc", "pincode_resolution"],
        ):
            villages = self._repository.get_village_by_pincode(pincode)

            if not villages:
                return {
                    "pincode": pincode,
                    "found": False,
                    "villages": [],
                    "hierarchy": None,
                }

            # Extract hierarchy from first village record
            first = villages[0]
            hierarchy = {
                "pincode": pincode,
                "found": True,
                "village_count": len(villages),
                "villages": [v.get("area_name", "") for v in villages],
                "subdistrict": first.get("subdistrict_name"),
                "district": first.get("district_name"),
                "state": first.get("state_name"),
                "coordinates": [
                    {
                        "latitude": v.get("latitude"),
                        "longitude": v.get("longitude"),
                        "village": v.get("area_name"),
                    }
                    for v in villages
                    if v.get("latitude") is not None
                ],
            }

            logger.info(
                "Pincode '%s' resolved: %d villages in %s, %s",
                pincode,
                len(villages),
                first.get("district_name"),
                first.get("state_name"),
            )

            return hierarchy

    def fuzzy_match_village(
        self,
        village_name: str,
        state: Optional[str] = None,
        limit: int = 5,
        threshold: float = 0.5,
    ) -> List[FuzzyMatch]:
        """
        Perform fuzzy matching on village name against the database.

        Uses rapidfuzz for high-performance fuzzy string matching with
        configurable threshold and result limit.

        Args:
            village_name: Village or area name to search for.
            state: Optional state name to narrow search scope.
            limit: Maximum number of results (default: 5).
            threshold: Minimum similarity score 0.0-1.0 (default: 0.5).

        Returns:
            List of FuzzyMatch results sorted by score descending.
        """
        logger.debug(
            "Fuzzy matching village='%s', state=%s, limit=%d, threshold=%.2f",
            village_name,
            state,
            limit,
            threshold,
        )

        with TraceContext(
            name="kyc_fuzzy_match_village",
            metadata={
                "village_name": village_name,
                "state": state,
                "limit": limit,
                "threshold": threshold,
            },
            tags=["kyc", "fuzzy_match"],
        ):
            return self._repository.fuzzy_search_village(
                name=village_name,
                state=state,
                limit=limit,
                threshold=threshold,
            )

    def get_confidence_score(self, match: FuzzyMatch) -> float:
        """
        Calculate confidence score for a fuzzy match result.

        The confidence score is based on:
        1. Fuzzy match score (primary factor, 70% weight)
        2. Contextual bonuses for pincode/district matches (up to 30%)

        The score is normalized to the range [0.0, 1.0].

        Args:
            match: FuzzyMatch result from fuzzy_match_village().

        Returns:
            Confidence score between 0.0 and 1.0.
        """
        # Base score from fuzzy match (already 0.0-1.0)
        base_score = match.score

        # Apply scoring algorithm:
        # - Direct fuzzy score contributes 70%
        # - Exact name match bonus: +15%
        # - Has pincode data bonus: +10%
        # - Has coordinates bonus: +5%
        confidence = base_score * 0.7

        # Exact match bonus
        village_data = match.village
        matched_name = match.matched_name
        if village_data.get("area_name", "").lower() == matched_name.lower():
            confidence += 0.15

        # Pincode availability bonus
        if village_data.get("pincode"):
            confidence += 0.10

        # Coordinates availability bonus
        if village_data.get("latitude") and village_data.get("longitude"):
            confidence += 0.05

        # Clamp to [0.0, 1.0]
        confidence = max(0.0, min(1.0, confidence))

        return round(confidence, 4)

    def tag_rbi_zone(self, district: str) -> RBIZoneType:
        """
        Classify a district by RBI zone type.

        Classification logic:
        - Metro: District is in the known metro districts list (pop > 1M)
        - Urban: District is in the known urban districts list (pop 100K-1M)
        - Semi-urban: District has >= 500 villages (pop 10K-100K proxy)
        - Rural: All other districts (pop < 10K proxy)

        Args:
            district: District name to classify.

        Returns:
            RBIZoneType enum value (rural, semi_urban, urban, metro).
        """
        if not district:
            return RBIZoneType.rural

        district_clean = district.strip()

        # Check metro districts
        if district_clean in RBI_ZONE_METRO_DISTRICTS:
            return RBIZoneType.metro

        # Check urban districts
        if district_clean in RBI_ZONE_URBAN_DISTRICTS:
            return RBIZoneType.urban

        # For remaining districts, use village count as a proxy
        # for semi-urban vs rural classification
        try:
            metrics = self._repository.get_district_metrics(
                district=district_clean,
                state="",  # We don't have state here, so search broadly
            )
            if metrics.village_count >= SEMI_URBAN_VILLAGE_THRESHOLD:
                return RBIZoneType.semi_urban
        except (ValueError, Exception) as e:
            logger.debug(
                "Could not get district metrics for '%s': %s", district_clean, e
            )

        return RBIZoneType.rural

    # ------------------------------------------------------------------
    # Private helper methods
    # ------------------------------------------------------------------

    def _mcp_query_villages(
        self,
        state_name: Optional[str] = None,
        district_name: Optional[str] = None,
        pincode: Optional[str] = None,
        area_name: Optional[str] = None,
        limit: int = 100,
    ) -> dict:
        """
        MCP tool wrapper for querying villages.

        Registered as a tool with the Strands Agent for database access.

        Args:
            state_name: Filter by state name.
            district_name: Filter by district name.
            pincode: Filter by pincode.
            area_name: Filter by area/village name (partial match).
            limit: Maximum results to return.

        Returns:
            Dictionary with villages list and count.
        """
        filters = VillageFilters(
            state_name=state_name,
            district_name=district_name,
            pincode=pincode,
            area_name=area_name,
            limit=limit,
        )
        results = self._repository.query_villages(filters)
        return {"villages": results, "count": len(results)}

    def _mcp_fuzzy_search(
        self,
        name: str,
        state: Optional[str] = None,
        limit: int = 5,
        threshold: float = 0.5,
    ) -> dict:
        """
        MCP tool wrapper for fuzzy village search.

        Registered as a tool with the Strands Agent for fuzzy matching.

        Args:
            name: Village name to search for.
            state: Optional state filter.
            limit: Maximum results.
            threshold: Minimum similarity score.

        Returns:
            Dictionary with matches list and count.
        """
        results = self._repository.fuzzy_search_village(
            name=name,
            state=state,
            limit=limit,
            threshold=threshold,
        )
        matches = [
            {
                "village": m.village,
                "score": m.score,
                "matched_name": m.matched_name,
            }
            for m in results
        ]
        return {"matches": matches, "count": len(matches)}

    def _refine_matches_by_pincode(
        self, matches: List[FuzzyMatch], pincode: str
    ) -> List[FuzzyMatch]:
        """
        Refine fuzzy matches by boosting those that match the given pincode.

        Matches with the correct pincode get a score boost, and are moved
        to the front of the list.

        Args:
            matches: List of FuzzyMatch results.
            pincode: Expected pincode.

        Returns:
            Refined and re-sorted list of FuzzyMatch results.
        """
        boosted = []
        others = []

        for match in matches:
            village_pincode = match.village.get("pincode", "")
            if village_pincode == pincode:
                # Boost score for pincode match
                boosted_score = min(1.0, match.score + 0.15)
                boosted.append(
                    FuzzyMatch(
                        village=match.village,
                        score=boosted_score,
                        matched_name=match.matched_name,
                    )
                )
            else:
                others.append(match)

        # Sort boosted by score, then append others
        boosted.sort(key=lambda m: m.score, reverse=True)
        others.sort(key=lambda m: m.score, reverse=True)

        return boosted + others

    def _refine_matches_by_district(
        self, matches: List[FuzzyMatch], district: str
    ) -> List[FuzzyMatch]:
        """
        Refine fuzzy matches by boosting those in the specified district.

        Args:
            matches: List of FuzzyMatch results.
            district: Expected district name.

        Returns:
            Refined and re-sorted list of FuzzyMatch results.
        """
        district_lower = district.lower().strip()
        boosted = []
        others = []

        for match in matches:
            match_district = match.village.get("district_name", "").lower().strip()
            if match_district == district_lower:
                boosted_score = min(1.0, match.score + 0.10)
                boosted.append(
                    FuzzyMatch(
                        village=match.village,
                        score=boosted_score,
                        matched_name=match.matched_name,
                    )
                )
            else:
                others.append(match)

        boosted.sort(key=lambda m: m.score, reverse=True)
        others.sort(key=lambda m: m.score, reverse=True)

        return boosted + others

    def _to_village_matches(self, fuzzy_matches: List[FuzzyMatch]) -> List[VillageMatch]:
        """
        Convert FuzzyMatch results to VillageMatch Pydantic models.

        Args:
            fuzzy_matches: List of FuzzyMatch dataclass instances.

        Returns:
            List of VillageMatch Pydantic models.
        """
        village_matches = []

        for fm in fuzzy_matches:
            village = fm.village
            confidence = self.get_confidence_score(fm)

            try:
                vm = VillageMatch(
                    village_code=village.get("village_code", ""),
                    area_name=village.get("area_name", ""),
                    confidence=confidence,
                    state_code=village.get("state_code", ""),
                    state_name=village.get("state_name", ""),
                    district_code=village.get("district_code", ""),
                    district_name=village.get("district_name", ""),
                    subdistrict_code=village.get("subdistrict_code", ""),
                    subdistrict_name=village.get("subdistrict_name", ""),
                    pincode=village.get("pincode"),
                    latitude=village.get("latitude"),
                    longitude=village.get("longitude"),
                )
                village_matches.append(vm)
            except Exception as e:
                logger.warning(
                    "Failed to convert FuzzyMatch to VillageMatch: %s", e
                )
                continue

        # Sort by confidence descending
        village_matches.sort(key=lambda m: m.confidence, reverse=True)
        return village_matches
