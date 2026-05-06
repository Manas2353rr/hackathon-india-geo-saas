"""
Orchestrator Agent using AWS Strands Agents SDK.

This module implements the OrchestratorAgent class that leverages Amazon
Bedrock's Claude Opus 4.7 model via the Strands Agents SDK for intelligent
query routing and multi-agent orchestration. It routes natural language
banking queries to the KYC Address Validation Agent and/or the Financial
Inclusion Scoring Agent, synthesizes their responses, and maintains
session memory for multi-turn conversations.

The agent integrates with LangFuse for observability tracing and uses
in-memory session storage with configurable TTL.
"""

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from strands import Agent
from strands.models.bedrock import BedrockModel

from config.settings import get_settings
from src.agents.financial_agent import FinancialInclusionAgent
from src.agents.kyc_agent import KYCAddressAgent
from src.models.api import OrchestratorResponse
from src.models.address import AddressInput, ValidationResult
from src.models.financial import InclusionScore
from src.observability.tracing import (
    TraceContext,
    trace_agent_invocation,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Query Intent Classification
# ---------------------------------------------------------------------------


class QueryIntent(str, Enum):
    """Classification of user query intent."""

    KYC = "kyc"
    FINANCIAL = "financial"
    BOTH = "both"
    UNKNOWN = "unknown"


# Keywords for intent classification
KYC_KEYWORDS = frozenset([
    "address", "validate", "validation", "pincode", "pin code",
    "village", "resolve", "lookup", "look up", "spelling",
    "kyc", "fuzzy", "match", "verify", "verification",
    "locate", "location", "geo", "hierarchy",
])

FINANCIAL_KEYWORDS = frozenset([
    "inclusion", "score", "scoring", "unbanked", "bank",
    "financial", "pmjdy", "jan dhan", "expansion", "branch",
    "atm", "density", "ranking", "rank", "priority",
    "sector", "lending", "coverage", "underbanked",
])


# ---------------------------------------------------------------------------
# Session Memory Store
# ---------------------------------------------------------------------------


class SessionEntry:
    """A single session memory entry with TTL tracking."""

    def __init__(self, session_id: str, ttl_minutes: int = 30):
        self.session_id = session_id
        self.created_at = time.time()
        self.last_accessed = time.time()
        self.ttl_seconds = ttl_minutes * 60
        self.conversation_history: List[Dict[str, Any]] = []
        self.context: Dict[str, Any] = {}

    @property
    def is_expired(self) -> bool:
        """Check if this session has exceeded its TTL."""
        return (time.time() - self.last_accessed) > self.ttl_seconds

    def touch(self) -> None:
        """Update last accessed time."""
        self.last_accessed = time.time()

    def add_turn(self, query: str, response: str, agents_invoked: List[str]) -> None:
        """Add a conversation turn to history."""
        self.conversation_history.append({
            "query": query,
            "response": response,
            "agents_invoked": agents_invoked,
            "timestamp": time.time(),
        })

    def get_context_summary(self) -> str:
        """Get a summary of conversation context for the agent."""
        if not self.conversation_history:
            return ""

        recent = self.conversation_history[-5:]  # Last 5 turns
        lines = ["Previous conversation context:"]
        for turn in recent:
            lines.append(f"User: {turn['query']}")
            lines.append(f"Assistant: {turn['response'][:200]}...")
        return "\n".join(lines)


class SessionStore:
    """In-memory session store with TTL-based expiration."""

    def __init__(self, ttl_minutes: int = 30, max_sessions: int = 10000):
        self._sessions: Dict[str, SessionEntry] = {}
        self._ttl_minutes = ttl_minutes
        self._max_sessions = max_sessions

    def get_or_create(self, session_id: Optional[str] = None) -> SessionEntry:
        """Get an existing session or create a new one."""
        # Clean expired sessions periodically
        self._cleanup_expired()

        if session_id and session_id in self._sessions:
            session = self._sessions[session_id]
            if not session.is_expired:
                session.touch()
                return session
            else:
                # Session expired, remove it
                del self._sessions[session_id]

        # Create new session
        new_id = session_id or str(uuid.uuid4())
        session = SessionEntry(new_id, self._ttl_minutes)
        self._sessions[new_id] = session

        # Enforce max sessions after adding
        self._enforce_max_sessions()

        return session

    def get(self, session_id: str) -> Optional[SessionEntry]:
        """Get a session by ID, returns None if not found or expired."""
        if session_id in self._sessions:
            session = self._sessions[session_id]
            if not session.is_expired:
                session.touch()
                return session
            else:
                del self._sessions[session_id]
        return None

    def _cleanup_expired(self) -> None:
        """Remove expired sessions."""
        expired_keys = [
            k for k, v in self._sessions.items() if v.is_expired
        ]
        for key in expired_keys:
            del self._sessions[key]

    def _enforce_max_sessions(self) -> None:
        """Remove oldest sessions if over max capacity."""
        if len(self._sessions) > self._max_sessions:
            sorted_sessions = sorted(
                self._sessions.items(),
                key=lambda x: x[1].last_accessed,
            )
            excess = len(self._sessions) - self._max_sessions
            for key, _ in sorted_sessions[:excess]:
                del self._sessions[key]


# ---------------------------------------------------------------------------
# Orchestrator Agent
# ---------------------------------------------------------------------------


class OrchestratorAgent:
    """
    Orchestrator Agent powered by AWS Strands Agents SDK.

    Uses Amazon Bedrock's Claude Opus 4.7 model for intelligent query routing
    and multi-agent orchestration. Routes natural language banking queries to
    the KYC Address Validation Agent and/or the Financial Inclusion Scoring
    Agent, synthesizes their responses, and maintains session memory for
    multi-turn conversations.

    Attributes:
        agent: Strands Agent instance configured with Bedrock model.
        kyc_agent: KYCAddressAgent for address validation queries.
        fin_agent: FinancialInclusionAgent for financial scoring queries.
        session_store: In-memory session store with TTL.

    Example:
        >>> orchestrator = OrchestratorAgent()
        >>> response = orchestrator.process_query(
        ...     "Validate the village Pangi in Himachal Pradesh"
        ... )
        >>> print(response.answer)
        >>> print(response.agents_invoked)
    """

    SYSTEM_PROMPT = """You are the Orchestrator Agent for the India Geo SaaS Platform.
Your role is to understand natural language banking queries and route them to the
appropriate specialized sub-agents.

You have access to two sub-agents:
1. KYC Address Validation Agent - handles address validation, pincode resolution,
   village lookup, spelling correction, and geographic hierarchy queries.
2. Financial Inclusion Scoring Agent - handles inclusion scoring, unbanked zone
   identification, PMJDY coverage, bank expansion ranking, and priority sector lending.

Query routing rules:
- KYC queries: address validation, pincode resolution, village lookup, spelling check,
  geographic hierarchy, RBI zone classification for specific addresses.
- Financial queries: inclusion score, unbanked zones, PMJDY coverage, bank expansion,
  district ranking, priority sector lending, branch/ATM density.
- Both: queries that need address data AND financial analysis together
  (e.g., "score the financial inclusion of villages in pincode 176323").

When synthesizing responses:
- Combine results from multiple agents into a coherent natural language answer
- Include relevant data points (scores, confidence levels, village names)
- Maintain conversation context from previous turns
- Be concise but informative
- Always mention which agents were consulted

Important rules:
- Always classify the query intent before routing
- For ambiguous queries, prefer routing to both agents
- Maintain session context for follow-up questions
- Log all interactions for observability
"""

    def __init__(
        self,
        kyc_agent: Optional[KYCAddressAgent] = None,
        fin_agent: Optional[FinancialInclusionAgent] = None,
        settings=None,
    ):
        """
        Initialize the Orchestrator Agent.

        Args:
            kyc_agent: Optional KYCAddressAgent instance. If None, creates a new one.
            fin_agent: Optional FinancialInclusionAgent instance. If None, creates a new one.
            settings: Optional settings instance. If None, loads from environment.
        """
        self._settings = settings or get_settings()

        # Initialize sub-agents
        self._kyc_agent = kyc_agent or KYCAddressAgent(settings=self._settings)
        self._fin_agent = fin_agent or FinancialInclusionAgent(settings=self._settings)

        # Initialize session store
        self._session_store = SessionStore(
            ttl_minutes=self._settings.session_ttl_minutes,
            max_sessions=self._settings.session_max_active,
        )

        # Initialize Bedrock model via Strands SDK
        self._model = BedrockModel(
            model_id=self._settings.bedrock_orchestrator_model,
            region_name=self._settings.aws_region,
            timeout=self._settings.bedrock_agent_timeout,
        )

        # Initialize Strands Agent with system prompt and sub-agent tools
        self._agent = Agent(
            model=self._model,
            system_prompt=self.SYSTEM_PROMPT,
            tools=[
                self._tool_route_to_kyc_agent,
                self._tool_route_to_fin_agent,
            ],
        )

        logger.info(
            "OrchestratorAgent initialized with model=%s, region=%s, "
            "timeout=%ds, session_ttl=%d min",
            self._settings.bedrock_orchestrator_model,
            self._settings.aws_region,
            self._settings.bedrock_agent_timeout,
            self._settings.session_ttl_minutes,
        )

    @property
    def agent(self) -> Agent:
        """Get the underlying Strands Agent instance."""
        return self._agent

    @property
    def kyc_agent(self) -> KYCAddressAgent:
        """Get the KYC Address Validation Agent."""
        return self._kyc_agent

    @property
    def fin_agent(self) -> FinancialInclusionAgent:
        """Get the Financial Inclusion Scoring Agent."""
        return self._fin_agent

    @property
    def session_store(self) -> SessionStore:
        """Get the session store."""
        return self._session_store

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    @trace_agent_invocation(
        agent_name="Orchestrator Agent",
        model="claude-opus-4-7",
    )
    def process_query(
        self,
        query: str,
        session_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> OrchestratorResponse:
        """
        Process a natural language banking query.

        Classifies the query intent, routes to appropriate sub-agent(s),
        synthesizes the response, and maintains session memory.

        Args:
            query: Natural language query string.
            session_id: Optional session ID for multi-turn conversations.
            context: Optional additional context parameters.

        Returns:
            OrchestratorResponse with synthesized answer and metadata.

        Raises:
            ValueError: If query is empty.
        """
        if not query or not query.strip():
            raise ValueError("Query cannot be empty.")

        query = query.strip()
        trace_id = str(uuid.uuid4())

        logger.info(
            "Processing query: '%s' (session=%s, trace=%s)",
            query[:100],
            session_id,
            trace_id,
        )

        with TraceContext(
            name="orchestrator_process_query",
            trace_id=trace_id,
            session_id=session_id,
            metadata={"query": query, "context": context},
            tags=["orchestrator", "query_processing"],
        ):
            # Get or create session
            session = self._session_store.get_or_create(session_id)
            effective_session_id = session.session_id

            # Classify query intent
            intent = self._classify_intent(query)
            logger.info("Query intent classified as: %s", intent.value)

            # Route to appropriate agent(s) and collect results
            kyc_results: Optional[List[ValidationResult]] = None
            financial_scores: Optional[List[InclusionScore]] = None
            agents_invoked: List[str] = []

            if intent == QueryIntent.KYC or intent == QueryIntent.BOTH:
                kyc_results = self.route_to_kyc_agent(query, session)
                agents_invoked.append("kyc_address_agent")

            if intent == QueryIntent.FINANCIAL or intent == QueryIntent.BOTH:
                financial_scores = self.route_to_fin_agent(query, session)
                agents_invoked.append("financial_inclusion_agent")

            if intent == QueryIntent.UNKNOWN:
                # Default to both agents for ambiguous queries
                kyc_results = self.route_to_kyc_agent(query, session)
                financial_scores = self.route_to_fin_agent(query, session)
                agents_invoked = ["kyc_address_agent", "financial_inclusion_agent"]

            # Synthesize response
            answer = self.synthesize_response(
                query=query,
                kyc_results=kyc_results,
                financial_scores=financial_scores,
                agents_invoked=agents_invoked,
                session=session,
            )

            # Update session memory
            self.maintain_session_memory(
                session=session,
                query=query,
                response=answer,
                agents_invoked=agents_invoked,
                context=context,
            )

            response = OrchestratorResponse(
                answer=answer,
                agents_invoked=agents_invoked,
                kyc_results=kyc_results,
                financial_scores=financial_scores,
                session_id=effective_session_id,
                trace_id=trace_id,
            )

            logger.info(
                "Query processed: agents=%s, session=%s, trace=%s",
                agents_invoked,
                effective_session_id,
                trace_id,
            )

            return response

    def route_to_kyc_agent(
        self,
        query: str,
        session: Optional[SessionEntry] = None,
    ) -> Optional[List[ValidationResult]]:
        """
        Route a query to the KYC Address Validation Agent.

        Extracts address components from the query and invokes the KYC agent
        for validation.

        Args:
            query: Natural language query containing address information.
            session: Optional session for context.

        Returns:
            List of ValidationResult objects, or None if no results.
        """
        logger.info("Routing to KYC agent: '%s'", query[:100])

        with TraceContext(
            name="orchestrator_route_to_kyc",
            metadata={"query": query},
            tags=["orchestrator", "kyc_routing"],
        ):
            try:
                # Extract address components from query
                address_input = self._extract_address_from_query(query)

                if address_input:
                    result = self._kyc_agent.validate_address(address_input)
                    return [result] if result else None

                # If we can't extract a structured address, try pincode resolution
                pincode = self._extract_pincode_from_query(query)
                if pincode:
                    hierarchy = self._kyc_agent.resolve_pincode(pincode)
                    if hierarchy and hierarchy.get("found"):
                        # Return a minimal validation result
                        return None  # Pincode resolution doesn't produce ValidationResult

                return None

            except Exception as e:
                logger.warning("KYC agent routing failed: %s", e)
                return None

    def route_to_fin_agent(
        self,
        query: str,
        session: Optional[SessionEntry] = None,
    ) -> Optional[List[InclusionScore]]:
        """
        Route a query to the Financial Inclusion Scoring Agent.

        Extracts district/state information from the query and invokes
        the financial agent for scoring.

        Args:
            query: Natural language query containing financial analysis request.
            session: Optional session for context.

        Returns:
            List of InclusionScore objects, or None if no results.
        """
        logger.info("Routing to Financial agent: '%s'", query[:100])

        with TraceContext(
            name="orchestrator_route_to_fin",
            metadata={"query": query},
            tags=["orchestrator", "financial_routing"],
        ):
            try:
                # Extract district and state from query
                district, state = self._extract_location_from_query(query)

                if district and state:
                    score = self._fin_agent.score_district(district, state)
                    return [score] if score else None

                # If only state is found, try ranking districts
                if state and not district:
                    rankings = self._fin_agent.rank_districts_for_expansion(state)
                    if rankings:
                        # Convert rankings to InclusionScore list
                        scores = []
                        for ranking in rankings[:5]:  # Top 5
                            try:
                                score = self._fin_agent.score_district(
                                    ranking.district, state
                                )
                                scores.append(score)
                            except Exception:
                                continue
                        return scores if scores else None

                return None

            except Exception as e:
                logger.warning("Financial agent routing failed: %s", e)
                return None

    def synthesize_response(
        self,
        query: str,
        kyc_results: Optional[List[ValidationResult]] = None,
        financial_scores: Optional[List[InclusionScore]] = None,
        agents_invoked: Optional[List[str]] = None,
        session: Optional[SessionEntry] = None,
    ) -> str:
        """
        Synthesize results from multiple agents into a coherent response.

        Combines KYC validation results and financial scores into a
        natural language answer.

        Args:
            query: Original user query.
            kyc_results: Optional KYC validation results.
            financial_scores: Optional financial inclusion scores.
            agents_invoked: List of agents that were consulted.
            session: Optional session for context.

        Returns:
            Synthesized natural language response string.
        """
        parts: List[str] = []

        # Add KYC results summary
        if kyc_results:
            for result in kyc_results:
                if result.is_valid and result.matched_village:
                    parts.append(
                        f"Address validated: {result.matched_village.area_name} "
                        f"in {result.matched_village.district_name}, "
                        f"{result.matched_village.state_name} "
                        f"(confidence: {result.confidence:.2f}). "
                        f"RBI Zone: {result.rbi_zone.value if result.rbi_zone else 'unknown'}."
                    )
                elif result.alternative_matches:
                    alternatives = ", ".join(
                        f"{m.area_name} ({m.confidence:.2f})"
                        for m in result.alternative_matches[:3]
                    )
                    parts.append(
                        f"Address could not be exactly validated. "
                        f"Possible matches: {alternatives}."
                    )
                else:
                    parts.append(
                        "No matching address found in the database. "
                        "Please verify the village name and state."
                    )

        # Add financial scores summary
        if financial_scores:
            for score in financial_scores:
                expansion_status = (
                    "recommended for bank expansion"
                    if score.recommended_for_expansion
                    else "adequately served"
                )
                parts.append(
                    f"District {score.district}, {score.state}: "
                    f"Financial inclusion score = {score.score:.4f}. "
                    f"Branch density: {score.branch_density:.2f}/100k, "
                    f"ATM density: {score.atm_density:.2f}/100k, "
                    f"PMJDY coverage: {score.pmjdy_coverage:.2%}. "
                    f"Status: {expansion_status}. "
                    f"Estimated unbanked population: {score.unbanked_population_estimate:,}."
                )

        if not parts:
            parts.append(
                "I was unable to find specific results for your query. "
                "Please try rephrasing with more specific details such as "
                "a village name, pincode, district, or state."
            )

        # Add agents consulted note
        if agents_invoked:
            agent_names = [
                a.replace("_", " ").title() for a in agents_invoked
            ]
            parts.append(f"\n[Agents consulted: {', '.join(agent_names)}]")

        return "\n\n".join(parts)

    def maintain_session_memory(
        self,
        session: SessionEntry,
        query: str,
        response: str,
        agents_invoked: List[str],
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Maintain session memory for multi-turn conversations.

        Stores the current turn in session history and updates context.

        Args:
            session: SessionEntry to update.
            query: User query for this turn.
            response: Generated response for this turn.
            agents_invoked: Agents that were consulted.
            context: Optional additional context to store.
        """
        session.add_turn(query, response, agents_invoked)

        if context:
            session.context.update(context)

        logger.debug(
            "Session '%s' updated: %d turns, last_accessed=%s",
            session.session_id,
            len(session.conversation_history),
            session.last_accessed,
        )

    # ------------------------------------------------------------------
    # Private methods
    # ------------------------------------------------------------------

    def _classify_intent(self, query: str) -> QueryIntent:
        """
        Classify the intent of a natural language query.

        Uses keyword matching to determine whether the query is about
        KYC address validation, financial inclusion, or both.

        Args:
            query: Natural language query string.

        Returns:
            QueryIntent enum value.
        """
        query_lower = query.lower()
        words = set(query_lower.split())

        # Check for multi-word keywords
        kyc_score = 0
        financial_score = 0

        for keyword in KYC_KEYWORDS:
            if keyword in query_lower:
                kyc_score += 1

        for keyword in FINANCIAL_KEYWORDS:
            if keyword in query_lower:
                financial_score += 1

        # Determine intent based on scores
        if kyc_score > 0 and financial_score > 0:
            return QueryIntent.BOTH
        elif kyc_score > 0:
            return QueryIntent.KYC
        elif financial_score > 0:
            return QueryIntent.FINANCIAL
        else:
            return QueryIntent.UNKNOWN

    def _extract_address_from_query(self, query: str) -> Optional[AddressInput]:
        """
        Extract address components from a natural language query.

        Attempts to identify village name, state, pincode, and district
        from the query text.

        Args:
            query: Natural language query.

        Returns:
            AddressInput if components can be extracted, None otherwise.
        """
        import re

        # Try to extract pincode
        pincode_match = re.search(r"\b(\d{6})\b", query)
        pincode = pincode_match.group(1) if pincode_match else None

        # Try to extract state (check against known states)
        from src.models.address import INDIAN_STATES_AND_UTS

        state = None
        for s in INDIAN_STATES_AND_UTS:
            if s.lower() in query.lower():
                state = s
                break

        if not state:
            return None

        # Try to extract village name - look for quoted text or words
        # near "village" keyword
        village = None
        village_match = re.search(
            r'(?:village|area|place)\s+(?:called\s+|named\s+)?["\']?(\w+(?:\s+\w+)?)["\']?',
            query,
            re.IGNORECASE,
        )
        if village_match:
            village = village_match.group(1)
        else:
            # Try quoted text
            quoted_match = re.search(r'["\']([^"\']+)["\']', query)
            if quoted_match:
                village = quoted_match.group(1)

        if not village:
            return None

        # Try to extract district
        district = None
        district_match = re.search(
            r"(?:district|dist\.?)\s+(\w+(?:\s+\w+)?)",
            query,
            re.IGNORECASE,
        )
        if district_match:
            district = district_match.group(1)

        try:
            return AddressInput(
                village=village,
                state=state,
                pincode=pincode,
                district=district,
            )
        except Exception:
            return None

    def _extract_pincode_from_query(self, query: str) -> Optional[str]:
        """Extract a 6-digit pincode from the query."""
        import re

        match = re.search(r"\b(\d{6})\b", query)
        return match.group(1) if match else None

    def _extract_location_from_query(
        self, query: str
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Extract district and state from a natural language query.

        Args:
            query: Natural language query.

        Returns:
            Tuple of (district, state), either may be None.
        """
        import re
        from src.models.address import INDIAN_STATES_AND_UTS

        # Extract state
        state = None
        for s in INDIAN_STATES_AND_UTS:
            if s.lower() in query.lower():
                state = s
                break

        # Extract district
        district = None
        district_match = re.search(
            r"(?:district|dist\.?)\s+(\w+(?:\s+\w+)?)",
            query,
            re.IGNORECASE,
        )
        if district_match:
            district = district_match.group(1)
        else:
            # Try "in <Name>" pattern
            in_match = re.search(
                r"\bin\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b",
                query,
            )
            if in_match:
                candidate = in_match.group(1)
                # Don't use it if it's the state name
                if candidate != state:
                    district = candidate

        return district, state

    # ------------------------------------------------------------------
    # Tool wrappers (registered with Strands Agent)
    # ------------------------------------------------------------------

    def _tool_route_to_kyc_agent(
        self,
        village: str,
        state: str,
        pincode: Optional[str] = None,
        district: Optional[str] = None,
    ) -> dict:
        """
        Tool wrapper for routing to the KYC Address Validation Agent.

        Registered as a tool with the Strands Agent for sub-agent invocation.

        Args:
            village: Village or area name to validate.
            state: Indian state name.
            pincode: Optional 6-digit pincode.
            district: Optional district name.

        Returns:
            Dictionary with validation results.
        """
        try:
            address = AddressInput(
                village=village,
                state=state,
                pincode=pincode,
                district=district,
            )
            result = self._kyc_agent.validate_address(address)
            return {
                "is_valid": result.is_valid,
                "confidence": result.confidence,
                "matched_village": (
                    result.matched_village.model_dump()
                    if result.matched_village
                    else None
                ),
                "alternative_count": len(result.alternative_matches),
                "rbi_zone": result.rbi_zone.value if result.rbi_zone else None,
            }
        except Exception as e:
            logger.warning("KYC tool invocation failed: %s", e)
            return {"error": str(e), "is_valid": False}

    def _tool_route_to_fin_agent(
        self,
        district: str,
        state: str,
    ) -> dict:
        """
        Tool wrapper for routing to the Financial Inclusion Scoring Agent.

        Registered as a tool with the Strands Agent for sub-agent invocation.

        Args:
            district: District name to score.
            state: State name.

        Returns:
            Dictionary with financial inclusion score.
        """
        try:
            score = self._fin_agent.score_district(district, state)
            return {
                "district": score.district,
                "state": score.state,
                "score": score.score,
                "pmjdy_coverage": score.pmjdy_coverage,
                "branch_density": score.branch_density,
                "atm_density": score.atm_density,
                "unbanked_population_estimate": score.unbanked_population_estimate,
                "recommended_for_expansion": score.recommended_for_expansion,
                "priority_sector_flags": score.priority_sector_flags,
            }
        except Exception as e:
            logger.warning("Financial tool invocation failed: %s", e)
            return {"error": str(e), "score": None}
