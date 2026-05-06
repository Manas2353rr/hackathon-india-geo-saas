"""
Financial Inclusion Scoring Agent using AWS Strands Agents SDK.

This module implements the FinancialInclusionAgent class that leverages Amazon
Bedrock's Claude Sonnet 4.6 model via the Strands Agents SDK for financial
inclusion analysis. It provides district scoring, unbanked zone identification,
PMJDY coverage estimation, priority sector lending tagging, and district
ranking for bank expansion planning.

The agent uses the PostgreSQL MCP server as a tool for database access and
integrates with LangFuse for observability tracing.
"""

import logging
from typing import List, Optional

from strands import Agent
from strands.models.bedrock import BedrockModel

from config.settings import get_settings
from src.database.repository import VillageRepository, VillageFilters
from src.models.enums import RBIZoneType
from src.models.financial import (
    DistrictRanking,
    InclusionScore,
    PMJDYMetrics,
    UnbankedZone,
)
from src.observability.tracing import (
    TraceContext,
    trace_agent_invocation,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants for Financial Inclusion Scoring
# ---------------------------------------------------------------------------

# Estimated average population per village (India census approximation)
ESTIMATED_POPULATION_PER_VILLAGE = 1500

# Baseline metrics for normalization (national averages as reference)
# Branch density: ~15 branches per 100k population (national average)
BASELINE_BRANCH_DENSITY = 15.0
# ATM density: ~22 ATMs per 100k population (national average)
BASELINE_ATM_DENSITY = 22.0

# Priority sector lending flags based on RBI guidelines
PRIORITY_SECTOR_FLAGS = {
    "agriculture": "Agriculture and Allied Activities",
    "msme": "Micro, Small and Medium Enterprises",
    "education": "Education Loans",
    "housing": "Housing (Weaker Sections)",
    "social_infrastructure": "Social Infrastructure",
    "renewable_energy": "Renewable Energy",
    "export_credit": "Export Credit",
}


# ---------------------------------------------------------------------------
# Financial Inclusion Scoring Agent
# ---------------------------------------------------------------------------


class FinancialInclusionAgent:
    """
    Financial Inclusion Scoring Agent powered by AWS Strands Agents SDK.

    Uses Amazon Bedrock's Claude Sonnet 4.6 model for intelligent financial
    inclusion analysis including district scoring, unbanked zone identification,
    PMJDY coverage estimation, and expansion ranking. Integrates with the
    PostgreSQL MCP server for database access and LangFuse for observability.

    The scoring algorithm uses a composite approach:
    - Branch density (configurable weight, default 0.4)
    - ATM density (configurable weight, default 0.3)
    - PMJDY coverage (configurable weight, default 0.3)

    Since actual banking/PMJDY data is not available in the village database,
    the agent estimates metrics using village count and geographic data as
    proxies for financial inclusion levels.

    Attributes:
        agent: Strands Agent instance configured with Bedrock model.
        repository: VillageRepository for direct database queries.
        settings: Application settings.

    Example:
        >>> agent = FinancialInclusionAgent()
        >>> score = agent.score_district("Chamba", "Himachal Pradesh")
        >>> print(score.score, score.recommended_for_expansion)
        0.35 True
    """

    # System prompt for the Financial Inclusion agent
    SYSTEM_PROMPT = """You are a Financial Inclusion Scoring Agent for the India Geo SaaS Platform.
Your role is to analyze financial inclusion metrics for Indian districts and identify
areas that need banking expansion.

Your capabilities:
1. Calculate composite financial inclusion scores for districts
2. Identify unbanked and underbanked zones based on geographic data
3. Estimate PMJDY (Pradhan Mantri Jan Dhan Yojana) coverage
4. Tag districts for RBI priority sector lending
5. Rank districts by bank expansion opportunity

Scoring methodology:
- Composite score = (branch_density_score * 0.4) + (atm_density_score * 0.3) + (pmjdy_coverage * 0.3)
- All scores normalized to 0.0-1.0 range
- Districts with score < 0.5 are flagged as unbanked zones
- Lower scores indicate higher expansion opportunity

Data interpretation:
- Village count serves as a proxy for population density
- Districts with fewer villages relative to area tend to be more rural
- Sub-district count indicates administrative complexity
- Pincode coverage indicates postal/banking infrastructure presence

Important rules:
- Always provide scores between 0.0 and 1.0
- Flag districts with score < 0.5 as recommended for expansion
- Consider RBI zone classification when assessing inclusion
- Rural areas typically have lower inclusion scores
- Use available geographic data to estimate banking access
"""

    def __init__(
        self,
        repository: Optional[VillageRepository] = None,
        settings=None,
    ):
        """
        Initialize the Financial Inclusion Scoring Agent.

        Args:
            repository: Optional VillageRepository instance. If None, creates
                a new one using the default database connection.
            settings: Optional settings instance. If None, loads from environment.
        """
        self._settings = settings or get_settings()
        self._repository = repository or VillageRepository()

        # Load scoring weights from settings
        self._weight_branch = self._settings.inclusion_score_weights_branch
        self._weight_atm = self._settings.inclusion_score_weights_atm
        self._weight_pmjdy = self._settings.inclusion_score_weights_pmjdy
        self._unbanked_threshold = self._settings.unbanked_zone_threshold

        # Initialize Bedrock model via Strands SDK
        self._model = BedrockModel(
            model_id=self._settings.bedrock_financial_model,
            region_name=self._settings.aws_region,
            timeout=self._settings.bedrock_agent_timeout,
        )

        # Initialize Strands Agent with system prompt and MCP tools
        self._agent = Agent(
            model=self._model,
            system_prompt=self.SYSTEM_PROMPT,
            tools=[self._mcp_get_district_metrics, self._mcp_aggregate_by_state],
        )

        logger.info(
            "FinancialInclusionAgent initialized with model=%s, region=%s, "
            "timeout=%ds, weights=(branch=%.2f, atm=%.2f, pmjdy=%.2f)",
            self._settings.bedrock_financial_model,
            self._settings.aws_region,
            self._settings.bedrock_agent_timeout,
            self._weight_branch,
            self._weight_atm,
            self._weight_pmjdy,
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
        agent_name="Financial Inclusion Scoring Agent",
        model="claude-sonnet-4-6",
    )
    def score_district(self, district: str, state: str) -> InclusionScore:
        """
        Calculate the composite financial inclusion score for a district.

        The score combines branch density, ATM density, and PMJDY coverage
        estimates using configurable weights. Since actual banking data is
        not available, metrics are estimated from village count and geographic
        data as proxies.

        Scoring logic:
        - Branch density score: estimated from village count and sub-district
          coverage (more sub-districts with pincode data = better access)
        - ATM density score: estimated from pincode coverage ratio
        - PMJDY coverage: estimated from coordinate data availability as a
          proxy for infrastructure presence

        Args:
            district: District name.
            state: State name.

        Returns:
            InclusionScore with composite score and component metrics.

        Raises:
            ValueError: If district or state is empty.
        """
        logger.info(
            "Scoring district='%s', state='%s'", district, state
        )

        with TraceContext(
            name="financial_score_district",
            metadata={"district": district, "state": state},
            tags=["financial", "district_scoring"],
        ):
            # Get district metrics from repository
            metrics = self._repository.get_district_metrics(district, state)

            # Calculate component scores
            branch_density = self._calculate_branch_density(metrics)
            atm_density = self._calculate_atm_density(metrics)
            pmjdy_coverage = self._calculate_pmjdy_coverage(metrics)

            # Calculate composite score
            composite_score = (
                self._weight_branch * self._normalize_density(branch_density, BASELINE_BRANCH_DENSITY)
                + self._weight_atm * self._normalize_density(atm_density, BASELINE_ATM_DENSITY)
                + self._weight_pmjdy * pmjdy_coverage
            )

            # Clamp to [0.0, 1.0]
            composite_score = max(0.0, min(1.0, round(composite_score, 4)))

            # Estimate unbanked population
            total_population = metrics.village_count * ESTIMATED_POPULATION_PER_VILLAGE
            unbanked_population = int(total_population * (1.0 - pmjdy_coverage))

            # Determine priority sector flags
            priority_flags = self._get_priority_sector_flags(
                composite_score, metrics
            )

            # Determine expansion recommendation
            recommended_for_expansion = composite_score < self._unbanked_threshold

            result = InclusionScore(
                district=district,
                state=state,
                score=composite_score,
                pmjdy_coverage=round(pmjdy_coverage, 4),
                branch_density=round(branch_density, 4),
                atm_density=round(atm_density, 4),
                unbanked_population_estimate=unbanked_population,
                priority_sector_flags=priority_flags,
                recommended_for_expansion=recommended_for_expansion,
            )

            logger.info(
                "District '%s' scored: score=%.4f, branch_density=%.2f, "
                "atm_density=%.2f, pmjdy=%.4f, recommended_expansion=%s",
                district,
                composite_score,
                branch_density,
                atm_density,
                pmjdy_coverage,
                recommended_for_expansion,
            )

            return result

    @trace_agent_invocation(
        agent_name="Financial Inclusion Scoring Agent",
        model="claude-sonnet-4-6",
    )
    def identify_unbanked_zones(
        self,
        state: str,
        threshold: Optional[float] = None,
    ) -> List[UnbankedZone]:
        """
        Identify unbanked zones in a state based on inclusion score threshold.

        A zone is considered unbanked if its inclusion score falls below the
        configured threshold (default 0.5). Returns districts that need
        banking expansion.

        Args:
            state: State name to analyze.
            threshold: Optional custom threshold (default from settings).

        Returns:
            List of UnbankedZone objects for districts below threshold.

        Raises:
            ValueError: If state is empty.
        """
        threshold = threshold if threshold is not None else self._unbanked_threshold

        logger.info(
            "Identifying unbanked zones in state='%s', threshold=%.2f",
            state,
            threshold,
        )

        with TraceContext(
            name="financial_identify_unbanked_zones",
            metadata={"state": state, "threshold": threshold},
            tags=["financial", "unbanked_zones"],
        ):
            # Get state aggregation to find all districts
            state_agg = self._repository.aggregate_by_state(state)

            unbanked_zones: List[UnbankedZone] = []

            for district_name in state_agg.districts:
                # Score each district
                try:
                    score = self.score_district(district_name, state)
                except Exception as e:
                    logger.warning(
                        "Failed to score district '%s': %s", district_name, e
                    )
                    continue

                # Check if below threshold
                if score.score < threshold:
                    # Get district metrics for zone details
                    metrics = self._repository.get_district_metrics(
                        district_name, state
                    )

                    # Estimate population
                    population = metrics.village_count * ESTIMATED_POPULATION_PER_VILLAGE

                    # Determine RBI zone
                    rbi_zone = self._classify_rbi_zone(metrics)

                    # Determine priority level based on score
                    priority_level = self._get_priority_level(score.score)

                    # Estimate nearest branch distance (proxy from village density)
                    nearest_branch_km = self._estimate_nearest_branch_distance(
                        metrics
                    )

                    zone = UnbankedZone(
                        district=district_name,
                        state=state,
                        subdistrict=None,
                        rbi_zone=rbi_zone,
                        inclusion_score=score.score,
                        population_estimate=population,
                        nearest_branch_distance_km=round(nearest_branch_km, 2),
                        village_count=metrics.village_count,
                        priority_level=priority_level,
                    )
                    unbanked_zones.append(zone)

            # Sort by inclusion score ascending (most underbanked first)
            unbanked_zones.sort(key=lambda z: z.inclusion_score)

            logger.info(
                "Found %d unbanked zones in state '%s' (threshold=%.2f)",
                len(unbanked_zones),
                state,
                threshold,
            )

            return unbanked_zones

    @trace_agent_invocation(
        agent_name="Financial Inclusion Scoring Agent",
        model="claude-sonnet-4-6",
    )
    def get_pmjdy_coverage(self, district: str, state: str) -> PMJDYMetrics:
        """
        Estimate PMJDY coverage metrics for a district.

        Since actual PMJDY data is not available in the database, this method
        estimates coverage based on available geographic data (village count,
        pincode coverage, coordinate availability) as proxies for banking
        infrastructure presence.

        Args:
            district: District name.
            state: State name.

        Returns:
            PMJDYMetrics with estimated coverage data.

        Raises:
            ValueError: If district or state is empty.
        """
        logger.info(
            "Getting PMJDY coverage for district='%s', state='%s'",
            district,
            state,
        )

        with TraceContext(
            name="financial_get_pmjdy_coverage",
            metadata={"district": district, "state": state},
            tags=["financial", "pmjdy_coverage"],
        ):
            metrics = self._repository.get_district_metrics(district, state)

            # Estimate total population
            total_population = metrics.village_count * ESTIMATED_POPULATION_PER_VILLAGE

            # Estimate coverage ratio from infrastructure proxies
            coverage_ratio = self._calculate_pmjdy_coverage(metrics)

            # Estimate account numbers based on coverage
            total_accounts = int(total_population * coverage_ratio * 0.8)
            active_accounts = int(total_accounts * 0.65)  # ~65% active
            zero_balance_accounts = total_accounts - active_accounts

            # Estimate RuPay cards (typically ~80% of accounts)
            rupay_cards = int(total_accounts * 0.80)

            # Estimate average balance (INR)
            # Lower inclusion areas tend to have lower balances
            avg_balance = 1500.0 + (coverage_ratio * 3500.0)

            result = PMJDYMetrics(
                district=district,
                state=state,
                total_accounts=total_accounts,
                active_accounts=active_accounts,
                zero_balance_accounts=zero_balance_accounts,
                coverage_ratio=round(coverage_ratio, 4),
                rupay_cards_issued=rupay_cards,
                average_balance=round(avg_balance, 2),
            )

            logger.info(
                "PMJDY coverage for '%s': ratio=%.4f, accounts=%d, active=%d",
                district,
                coverage_ratio,
                total_accounts,
                active_accounts,
            )

            return result

    @trace_agent_invocation(
        agent_name="Financial Inclusion Scoring Agent",
        model="claude-sonnet-4-6",
    )
    def tag_priority_sector_lending(
        self, district: str, state: str
    ) -> List[str]:
        """
        Tag a district with applicable RBI priority sector lending flags.

        Based on the district's inclusion score and characteristics, determines
        which RBI priority sector lending categories apply.

        Args:
            district: District name.
            state: State name.

        Returns:
            List of priority sector lending flag descriptions.

        Raises:
            ValueError: If district or state is empty.
        """
        logger.info(
            "Tagging priority sector lending for district='%s', state='%s'",
            district,
            state,
        )

        with TraceContext(
            name="financial_tag_priority_sector",
            metadata={"district": district, "state": state},
            tags=["financial", "priority_sector"],
        ):
            metrics = self._repository.get_district_metrics(district, state)
            score = self.score_district(district, state)

            flags = self._get_priority_sector_flags(score.score, metrics)

            logger.info(
                "Priority sector flags for '%s': %s", district, flags
            )

            return flags

    @trace_agent_invocation(
        agent_name="Financial Inclusion Scoring Agent",
        model="claude-sonnet-4-6",
    )
    def rank_districts_for_expansion(
        self, state: str
    ) -> List[DistrictRanking]:
        """
        Rank all districts in a state by bank expansion opportunity.

        Districts with the lowest inclusion scores rank highest (most
        opportunity for expansion). Includes village counts, unbanked
        village estimates, and expansion potential ratings.

        Args:
            state: State name.

        Returns:
            List of DistrictRanking objects sorted by rank (1 = highest
            opportunity).

        Raises:
            ValueError: If state is empty.
        """
        logger.info("Ranking districts for expansion in state='%s'", state)

        with TraceContext(
            name="financial_rank_districts",
            metadata={"state": state},
            tags=["financial", "district_ranking"],
        ):
            # Get all districts in the state
            state_agg = self._repository.aggregate_by_state(state)

            scored_districts = []

            for district_name in state_agg.districts:
                try:
                    score = self.score_district(district_name, state)
                    metrics = self._repository.get_district_metrics(
                        district_name, state
                    )

                    scored_districts.append((district_name, score, metrics))
                except Exception as e:
                    logger.warning(
                        "Failed to score district '%s' for ranking: %s",
                        district_name,
                        e,
                    )
                    continue

            # Sort by score ascending (lowest score = highest opportunity)
            scored_districts.sort(key=lambda x: x[1].score)

            # Build rankings
            rankings: List[DistrictRanking] = []

            for rank, (district_name, score, metrics) in enumerate(
                scored_districts, start=1
            ):
                # Estimate unbanked villages
                unbanked_ratio = 1.0 - score.pmjdy_coverage
                unbanked_villages = int(metrics.village_count * unbanked_ratio)

                # Determine expansion potential
                expansion_potential = self._get_expansion_potential(score.score)

                # Determine RBI zone
                rbi_zone = self._classify_rbi_zone(metrics)

                ranking = DistrictRanking(
                    rank=rank,
                    district=district_name,
                    state=state,
                    inclusion_score=score.score,
                    village_count=metrics.village_count,
                    unbanked_villages=unbanked_villages,
                    expansion_potential=expansion_potential,
                    rbi_zone=rbi_zone,
                )
                rankings.append(ranking)

            logger.info(
                "Ranked %d districts in state '%s' for expansion",
                len(rankings),
                state,
            )

            return rankings

    # ------------------------------------------------------------------
    # Private scoring methods
    # ------------------------------------------------------------------

    def _calculate_branch_density(self, metrics) -> float:
        """
        Calculate estimated branch density per 100k population.

        Uses sub-district count and pincode coverage as proxies for
        banking branch presence. More sub-districts with pincode data
        suggests better banking infrastructure.

        Args:
            metrics: DistrictMetrics from repository.

        Returns:
            Estimated branch density per 100k population.
        """
        if metrics.village_count == 0:
            return 0.0

        # Estimate population
        population = metrics.village_count * ESTIMATED_POPULATION_PER_VILLAGE

        # Estimate branches: use sub-district count as proxy
        # Assumption: each sub-district with pincode coverage has ~2-3 branches
        estimated_branches = metrics.subdistrict_count * 2.5

        # Adjust based on pincode coverage ratio
        if metrics.village_count > 0:
            pincode_ratio = metrics.has_pincode_count / metrics.village_count
            estimated_branches *= (0.5 + pincode_ratio * 0.5)

        # Calculate density per 100k
        density = (estimated_branches / population) * 100000

        return max(0.0, density)

    def _calculate_atm_density(self, metrics) -> float:
        """
        Calculate estimated ATM density per 100k population.

        Uses pincode coverage as a proxy for ATM availability.
        Areas with better pincode coverage tend to have more ATMs.

        Args:
            metrics: DistrictMetrics from repository.

        Returns:
            Estimated ATM density per 100k population.
        """
        if metrics.village_count == 0:
            return 0.0

        # Estimate population
        population = metrics.village_count * ESTIMATED_POPULATION_PER_VILLAGE

        # Estimate ATMs: typically 1.5x branch count
        # Use pincode coverage as primary proxy
        pincode_ratio = (
            metrics.has_pincode_count / metrics.village_count
            if metrics.village_count > 0
            else 0.0
        )

        # Estimated ATMs based on sub-districts and pincode coverage
        estimated_atms = metrics.subdistrict_count * 3.5 * pincode_ratio

        # Coordinate coverage bonus (indicates better mapped/developed areas)
        if metrics.village_count > 0:
            coord_ratio = metrics.has_coordinates_count / metrics.village_count
            estimated_atms *= (0.7 + coord_ratio * 0.3)

        # Calculate density per 100k
        density = (estimated_atms / population) * 100000

        return max(0.0, density)

    def _calculate_pmjdy_coverage(self, metrics) -> float:
        """
        Estimate PMJDY coverage ratio for a district.

        Uses coordinate data availability and pincode coverage as proxies
        for banking infrastructure presence, which correlates with PMJDY
        account penetration.

        Args:
            metrics: DistrictMetrics from repository.

        Returns:
            Estimated PMJDY coverage ratio (0.0 to 1.0).
        """
        if metrics.village_count == 0:
            return 0.0

        # Pincode coverage ratio (primary indicator)
        pincode_ratio = metrics.has_pincode_count / metrics.village_count

        # Coordinate coverage ratio (secondary indicator)
        coord_ratio = metrics.has_coordinates_count / metrics.village_count

        # Composite PMJDY estimate:
        # - 60% weight on pincode coverage (postal infrastructure = banking access)
        # - 40% weight on coordinate coverage (mapped areas = developed areas)
        coverage = pincode_ratio * 0.6 + coord_ratio * 0.4

        # Clamp to [0.0, 1.0]
        return max(0.0, min(1.0, coverage))

    def _normalize_density(self, density: float, baseline: float) -> float:
        """
        Normalize a density value to 0.0-1.0 range using baseline.

        Uses a sigmoid-like normalization where the baseline represents
        the midpoint (0.5 score).

        Args:
            density: Raw density value.
            baseline: National average baseline for normalization.

        Returns:
            Normalized score between 0.0 and 1.0.
        """
        if baseline <= 0:
            return 0.0

        # Simple ratio-based normalization capped at 1.0
        normalized = density / (baseline * 2.0)
        return max(0.0, min(1.0, normalized))

    def _get_priority_sector_flags(
        self, score: float, metrics
    ) -> List[str]:
        """
        Determine applicable priority sector lending flags.

        Based on inclusion score and district characteristics:
        - Score < 0.3: All priority sectors apply
        - Score < 0.5: Agriculture, MSME, Housing apply
        - Score < 0.7: Agriculture, MSME apply
        - Score >= 0.7: Minimal flags

        Args:
            score: Composite inclusion score.
            metrics: DistrictMetrics from repository.

        Returns:
            List of priority sector flag descriptions.
        """
        flags = []

        if score < 0.7:
            flags.append(PRIORITY_SECTOR_FLAGS["agriculture"])
            flags.append(PRIORITY_SECTOR_FLAGS["msme"])

        if score < 0.5:
            flags.append(PRIORITY_SECTOR_FLAGS["housing"])
            flags.append(PRIORITY_SECTOR_FLAGS["social_infrastructure"])

        if score < 0.3:
            flags.append(PRIORITY_SECTOR_FLAGS["education"])
            flags.append(PRIORITY_SECTOR_FLAGS["renewable_energy"])

        return flags

    def _get_priority_level(self, score: float) -> str:
        """
        Determine priority level based on inclusion score.

        Args:
            score: Inclusion score (0.0 to 1.0).

        Returns:
            Priority level string: "high", "medium", or "low".
        """
        if score < 0.3:
            return "high"
        elif score < 0.5:
            return "medium"
        else:
            return "low"

    def _get_expansion_potential(self, score: float) -> str:
        """
        Determine expansion potential rating based on inclusion score.

        Args:
            score: Inclusion score (0.0 to 1.0).

        Returns:
            Expansion potential: "very_high", "high", "medium", or "low".
        """
        if score < 0.25:
            return "very_high"
        elif score < 0.5:
            return "high"
        elif score < 0.75:
            return "medium"
        else:
            return "low"

    def _classify_rbi_zone(self, metrics) -> RBIZoneType:
        """
        Classify a district's RBI zone based on village count.

        Uses village count as a proxy for population density:
        - >= 1000 villages: likely urban/metro area
        - >= 500 villages: semi-urban
        - < 500 villages: rural

        Args:
            metrics: DistrictMetrics from repository.

        Returns:
            RBIZoneType enum value.
        """
        if metrics.village_count >= 1000:
            return RBIZoneType.urban
        elif metrics.village_count >= 500:
            return RBIZoneType.semi_urban
        else:
            return RBIZoneType.rural

    def _estimate_nearest_branch_distance(self, metrics) -> float:
        """
        Estimate average distance to nearest bank branch in km.

        Uses village density and sub-district count as proxies.
        More sub-districts and better pincode coverage suggest
        shorter distances to banking facilities.

        Args:
            metrics: DistrictMetrics from repository.

        Returns:
            Estimated distance in kilometers.
        """
        if metrics.village_count == 0 or metrics.subdistrict_count == 0:
            return 50.0  # Default high distance for unknown areas

        # Villages per sub-district (higher = more spread out)
        villages_per_subdistrict = metrics.village_count / metrics.subdistrict_count

        # Pincode coverage factor (better coverage = closer branches)
        pincode_ratio = (
            metrics.has_pincode_count / metrics.village_count
            if metrics.village_count > 0
            else 0.0
        )

        # Base distance estimate (km)
        # More villages per sub-district = more spread out = farther
        base_distance = villages_per_subdistrict * 0.5

        # Adjust by pincode coverage (better coverage = closer)
        adjusted_distance = base_distance * (1.5 - pincode_ratio)

        # Clamp to reasonable range [1.0, 100.0] km
        return max(1.0, min(100.0, adjusted_distance))

    # ------------------------------------------------------------------
    # MCP Tool wrappers (registered with Strands Agent)
    # ------------------------------------------------------------------

    def _mcp_get_district_metrics(
        self,
        district: str,
        state: str,
    ) -> dict:
        """
        MCP tool wrapper for getting district metrics.

        Registered as a tool with the Strands Agent for database access.

        Args:
            district: District name.
            state: State name.

        Returns:
            Dictionary with district metrics.
        """
        metrics = self._repository.get_district_metrics(district, state)
        return {
            "district_name": metrics.district_name,
            "state_name": metrics.state_name,
            "village_count": metrics.village_count,
            "subdistrict_count": metrics.subdistrict_count,
            "has_pincode_count": metrics.has_pincode_count,
            "has_coordinates_count": metrics.has_coordinates_count,
        }

    def _mcp_aggregate_by_state(self, state: str) -> dict:
        """
        MCP tool wrapper for state-level aggregation.

        Registered as a tool with the Strands Agent for database access.

        Args:
            state: State name.

        Returns:
            Dictionary with state aggregation metrics.
        """
        agg = self._repository.aggregate_by_state(state)
        return {
            "state_name": agg.state_name,
            "state_code": agg.state_code,
            "district_count": agg.district_count,
            "subdistrict_count": agg.subdistrict_count,
            "village_count": agg.village_count,
            "districts": agg.districts,
        }
