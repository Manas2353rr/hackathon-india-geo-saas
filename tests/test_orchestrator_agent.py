"""
Unit tests for the OrchestratorAgent.

Tests cover:
- Query intent classification
- Session memory management (creation, TTL, multi-turn)
- Response synthesis from KYC and financial results
- OrchestratorAgent initialization and properties
"""

import time
from unittest.mock import MagicMock, patch

import pytest

from src.agents.orchestrator_agent import (
    OrchestratorAgent,
    QueryIntent,
    SessionEntry,
    SessionStore,
)
from src.models.address import ValidationResult, VillageMatch
from src.models.enums import RBIZoneType
from src.models.financial import InclusionScore


# ---------------------------------------------------------------------------
# SessionEntry Tests
# ---------------------------------------------------------------------------


class TestSessionEntry:
    """Tests for SessionEntry."""

    def test_creation(self):
        entry = SessionEntry("test-session-id", ttl_minutes=30)
        assert entry.session_id == "test-session-id"
        assert entry.ttl_seconds == 1800
        assert entry.conversation_history == []
        assert entry.context == {}
        assert not entry.is_expired

    def test_is_expired(self):
        entry = SessionEntry("test", ttl_minutes=0)
        # TTL of 0 minutes means 0 seconds, should expire immediately
        # Need to wait a tiny bit
        entry.last_accessed = time.time() - 1
        assert entry.is_expired

    def test_not_expired(self):
        entry = SessionEntry("test", ttl_minutes=30)
        assert not entry.is_expired

    def test_touch_updates_last_accessed(self):
        entry = SessionEntry("test", ttl_minutes=30)
        old_time = entry.last_accessed
        time.sleep(0.01)
        entry.touch()
        assert entry.last_accessed >= old_time

    def test_add_turn(self):
        entry = SessionEntry("test", ttl_minutes=30)
        entry.add_turn("Hello", "Hi there", ["kyc_agent"])
        assert len(entry.conversation_history) == 1
        assert entry.conversation_history[0]["query"] == "Hello"
        assert entry.conversation_history[0]["response"] == "Hi there"
        assert entry.conversation_history[0]["agents_invoked"] == ["kyc_agent"]

    def test_get_context_summary_empty(self):
        entry = SessionEntry("test", ttl_minutes=30)
        assert entry.get_context_summary() == ""

    def test_get_context_summary_with_history(self):
        entry = SessionEntry("test", ttl_minutes=30)
        entry.add_turn("Query 1", "Response 1", ["kyc_agent"])
        entry.add_turn("Query 2", "Response 2", ["financial_agent"])
        summary = entry.get_context_summary()
        assert "Query 1" in summary
        assert "Query 2" in summary


# ---------------------------------------------------------------------------
# SessionStore Tests
# ---------------------------------------------------------------------------


class TestSessionStore:
    """Tests for SessionStore."""

    def test_create_new_session(self):
        store = SessionStore(ttl_minutes=30)
        session = store.get_or_create()
        assert session is not None
        assert session.session_id is not None

    def test_create_with_specific_id(self):
        store = SessionStore(ttl_minutes=30)
        session = store.get_or_create("my-session-id")
        assert session.session_id == "my-session-id"

    def test_get_existing_session(self):
        store = SessionStore(ttl_minutes=30)
        session1 = store.get_or_create("session-1")
        session1.add_turn("test", "response", [])
        session2 = store.get_or_create("session-1")
        assert session2 is session1
        assert len(session2.conversation_history) == 1

    def test_get_expired_session_creates_new(self):
        store = SessionStore(ttl_minutes=0)
        session1 = store.get_or_create("session-1")
        session1.last_accessed = time.time() - 1  # Force expiration
        session2 = store.get_or_create("session-1")
        assert session2 is not session1
        assert len(session2.conversation_history) == 0

    def test_get_nonexistent_returns_none(self):
        store = SessionStore(ttl_minutes=30)
        result = store.get("nonexistent")
        assert result is None

    def test_get_existing_returns_session(self):
        store = SessionStore(ttl_minutes=30)
        store.get_or_create("my-session")
        result = store.get("my-session")
        assert result is not None
        assert result.session_id == "my-session"

    def test_cleanup_expired(self):
        store = SessionStore(ttl_minutes=0)
        session = store.get_or_create("old-session")
        session.last_accessed = time.time() - 1  # Force expiration
        # Trigger cleanup by creating a new session
        store.get_or_create("new-session")
        assert store.get("old-session") is None

    def test_max_sessions_enforcement(self):
        store = SessionStore(ttl_minutes=30, max_sessions=3)
        s1 = store.get_or_create("session-1")
        s1.last_accessed = time.time() - 100  # Oldest
        s2 = store.get_or_create("session-2")
        s2.last_accessed = time.time() - 50
        s3 = store.get_or_create("session-3")
        s3.last_accessed = time.time() - 10
        # Adding a 4th should trigger cleanup of the oldest
        store.get_or_create("session-4")
        # session-1 should be evicted (oldest by last_accessed)
        assert store.get("session-1") is None
        # session-4 should exist
        assert store.get("session-4") is not None


# ---------------------------------------------------------------------------
# QueryIntent Classification Tests
# ---------------------------------------------------------------------------


class TestQueryIntentClassification:
    """Tests for query intent classification logic."""

    @pytest.fixture
    def orchestrator(self):
        """Create an OrchestratorAgent with mocked dependencies."""
        with patch("src.agents.orchestrator_agent.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                bedrock_orchestrator_model="anthropic.claude-opus-4-7",
                aws_region="us-east-1",
                bedrock_agent_timeout=30,
                session_ttl_minutes=30,
                session_max_active=10000,
                bedrock_kyc_model="anthropic.claude-sonnet-4-6",
                bedrock_financial_model="anthropic.claude-sonnet-4-6",
                inclusion_score_weights_branch=0.4,
                inclusion_score_weights_atm=0.3,
                inclusion_score_weights_pmjdy=0.3,
                unbanked_zone_threshold=0.5,
                aws_access_key_id="test",
                aws_secret_access_key="test",
                neon_database_url="postgresql://test:test@localhost/test",
                langfuse_public_key="test",
                langfuse_secret_key="test",
                langfuse_host="http://localhost",
                fuzzy_match_threshold=0.7,
                fuzzy_match_max_alternatives=5,
            )
            with patch("src.agents.orchestrator_agent.KYCAddressAgent"):
                with patch("src.agents.orchestrator_agent.FinancialInclusionAgent"):
                    with patch("src.agents.orchestrator_agent.BedrockModel"):
                        with patch("src.agents.orchestrator_agent.Agent"):
                            agent = OrchestratorAgent()
                            return agent

    def test_kyc_intent(self, orchestrator):
        assert orchestrator._classify_intent("validate address for Pangi village") == QueryIntent.KYC
        assert orchestrator._classify_intent("resolve pincode 176323") == QueryIntent.KYC
        assert orchestrator._classify_intent("lookup village spelling") == QueryIntent.KYC

    def test_financial_intent(self, orchestrator):
        assert orchestrator._classify_intent("score financial inclusion for Chamba") == QueryIntent.FINANCIAL
        assert orchestrator._classify_intent("identify unbanked zones in Rajasthan") == QueryIntent.FINANCIAL
        assert orchestrator._classify_intent("rank districts for bank expansion") == QueryIntent.FINANCIAL
        assert orchestrator._classify_intent("PMJDY coverage in Bihar") == QueryIntent.FINANCIAL

    def test_both_intent(self, orchestrator):
        assert orchestrator._classify_intent(
            "validate address and score inclusion for village in Rajasthan"
        ) == QueryIntent.BOTH
        assert orchestrator._classify_intent(
            "lookup village and check bank coverage"
        ) == QueryIntent.BOTH

    def test_unknown_intent(self, orchestrator):
        assert orchestrator._classify_intent("hello world") == QueryIntent.UNKNOWN
        assert orchestrator._classify_intent("what is the weather today") == QueryIntent.UNKNOWN


# ---------------------------------------------------------------------------
# Response Synthesis Tests
# ---------------------------------------------------------------------------


class TestResponseSynthesis:
    """Tests for response synthesis logic."""

    @pytest.fixture
    def orchestrator(self):
        """Create an OrchestratorAgent with mocked dependencies."""
        with patch("src.agents.orchestrator_agent.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                bedrock_orchestrator_model="anthropic.claude-opus-4-7",
                aws_region="us-east-1",
                bedrock_agent_timeout=30,
                session_ttl_minutes=30,
                session_max_active=10000,
                bedrock_kyc_model="anthropic.claude-sonnet-4-6",
                bedrock_financial_model="anthropic.claude-sonnet-4-6",
                inclusion_score_weights_branch=0.4,
                inclusion_score_weights_atm=0.3,
                inclusion_score_weights_pmjdy=0.3,
                unbanked_zone_threshold=0.5,
                aws_access_key_id="test",
                aws_secret_access_key="test",
                neon_database_url="postgresql://test:test@localhost/test",
                langfuse_public_key="test",
                langfuse_secret_key="test",
                langfuse_host="http://localhost",
                fuzzy_match_threshold=0.7,
                fuzzy_match_max_alternatives=5,
            )
            with patch("src.agents.orchestrator_agent.KYCAddressAgent"):
                with patch("src.agents.orchestrator_agent.FinancialInclusionAgent"):
                    with patch("src.agents.orchestrator_agent.BedrockModel"):
                        with patch("src.agents.orchestrator_agent.Agent"):
                            agent = OrchestratorAgent()
                            return agent

    def test_synthesize_with_kyc_valid_result(self, orchestrator):
        kyc_result = ValidationResult(
            is_valid=True,
            confidence=0.95,
            matched_village=VillageMatch(
                village_code="V001",
                area_name="Pangi",
                confidence=0.95,
                state_code="02",
                state_name="Himachal Pradesh",
                district_code="D01",
                district_name="Chamba",
                subdistrict_code="SD01",
                subdistrict_name="Pangi",
                pincode="176323",
            ),
            alternative_matches=[],
            rbi_zone=RBIZoneType.rural,
            validation_errors=[],
        )

        response = orchestrator.synthesize_response(
            query="validate Pangi",
            kyc_results=[kyc_result],
            agents_invoked=["kyc_address_agent"],
        )

        assert "Pangi" in response
        assert "Chamba" in response
        assert "0.95" in response
        assert "rural" in response

    def test_synthesize_with_financial_score(self, orchestrator):
        fin_score = InclusionScore(
            district="Chamba",
            state="Himachal Pradesh",
            score=0.35,
            pmjdy_coverage=0.45,
            branch_density=8.5,
            atm_density=12.0,
            unbanked_population_estimate=150000,
            priority_sector_flags=["Agriculture and Allied Activities"],
            recommended_for_expansion=True,
        )

        response = orchestrator.synthesize_response(
            query="score Chamba",
            financial_scores=[fin_score],
            agents_invoked=["financial_inclusion_agent"],
        )

        assert "Chamba" in response
        assert "0.35" in response
        assert "recommended for bank expansion" in response

    def test_synthesize_no_results(self, orchestrator):
        response = orchestrator.synthesize_response(
            query="something random",
            kyc_results=None,
            financial_scores=None,
            agents_invoked=[],
        )

        assert "unable to find" in response.lower()

    def test_synthesize_with_agents_note(self, orchestrator):
        response = orchestrator.synthesize_response(
            query="test",
            kyc_results=None,
            financial_scores=None,
            agents_invoked=["kyc_address_agent", "financial_inclusion_agent"],
        )

        assert "Agents consulted" in response


# ---------------------------------------------------------------------------
# OrchestratorAgent Initialization Tests
# ---------------------------------------------------------------------------


class TestOrchestratorAgentInit:
    """Tests for OrchestratorAgent initialization."""

    def test_initialization_with_mocks(self):
        """Test that OrchestratorAgent initializes correctly with mocked deps."""
        with patch("src.agents.orchestrator_agent.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                bedrock_orchestrator_model="anthropic.claude-opus-4-7",
                aws_region="us-east-1",
                bedrock_agent_timeout=30,
                session_ttl_minutes=30,
                session_max_active=10000,
                bedrock_kyc_model="anthropic.claude-sonnet-4-6",
                bedrock_financial_model="anthropic.claude-sonnet-4-6",
                inclusion_score_weights_branch=0.4,
                inclusion_score_weights_atm=0.3,
                inclusion_score_weights_pmjdy=0.3,
                unbanked_zone_threshold=0.5,
                aws_access_key_id="test",
                aws_secret_access_key="test",
                neon_database_url="postgresql://test:test@localhost/test",
                langfuse_public_key="test",
                langfuse_secret_key="test",
                langfuse_host="http://localhost",
                fuzzy_match_threshold=0.7,
                fuzzy_match_max_alternatives=5,
            )
            mock_kyc = MagicMock()
            mock_fin = MagicMock()

            with patch("src.agents.orchestrator_agent.BedrockModel") as mock_model:
                with patch("src.agents.orchestrator_agent.Agent") as mock_agent:
                    agent = OrchestratorAgent(
                        kyc_agent=mock_kyc,
                        fin_agent=mock_fin,
                    )

                    assert agent.kyc_agent is mock_kyc
                    assert agent.fin_agent is mock_fin
                    assert agent.session_store is not None

                    # Verify BedrockModel was called with correct params
                    mock_model.assert_called_once_with(
                        model_id="anthropic.claude-opus-4-7",
                        region_name="us-east-1",
                        timeout=30,
                    )

                    # Verify Agent was created with system prompt and tools
                    mock_agent.assert_called_once()
                    call_kwargs = mock_agent.call_args[1]
                    assert "system_prompt" in call_kwargs
                    assert "tools" in call_kwargs
                    assert len(call_kwargs["tools"]) == 2
