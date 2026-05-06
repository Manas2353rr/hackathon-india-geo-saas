"""
India Geo SaaS Platform - Main Application Entry Point.

This module initializes the FastAPI application, connects agents to the
PostgreSQL MCP server, and configures the AgentCore runtime. It serves as
the single entry point for both local development and AgentCore deployment.

Architecture:
    Client → FastAPI → Orchestrator Agent (Opus 4.7)
                          ├── KYC Agent (Sonnet 4.6) → PostgreSQL MCP → NeonDB
                          └── Financial Agent (Sonnet 4.6) → PostgreSQL MCP → NeonDB
"""

import logging
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config.settings import get_settings
from src.agents.kyc_agent import KYCAddressAgent
from src.agents.financial_agent import FinancialInclusionAgent
from src.agents.orchestrator_agent import OrchestratorAgent
from src.api.auth import verify_api_key
from src.api.rate_limiter import RateLimitMiddleware
from src.api.error_handlers import register_error_handlers
from src.database.connection import get_db_manager
from src.models.address import AddressInput
from src.models.api import (
    AddressRequest,
    AddressResponse,
    ErrorResponse,
    HealthResponse,
    OrchestratorResponse,
    QueryRequest,
    ScoringRequest,
    ScoringResponse,
)
from src.observability.logger import setup_logging, get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Global agent instances (initialized on startup)
# ---------------------------------------------------------------------------

_kyc_agent: Optional[KYCAddressAgent] = None
_fin_agent: Optional[FinancialInclusionAgent] = None
_orchestrator: Optional[OrchestratorAgent] = None


# ---------------------------------------------------------------------------
# Application Lifecycle
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Initializes agents, MCP connections, and database on startup.
    Cleans up resources on shutdown.
    """
    global _kyc_agent, _fin_agent, _orchestrator

    # Startup
    logger.info("Starting India Geo SaaS Platform...")
    setup_logging()

    settings = get_settings()

    # Initialize database connection (connects to NeonDB via MCP)
    logger.info("Connecting to NeonDB (us-east-2) via PostgreSQL MCP...")
    db_manager = get_db_manager()
    logger.info("✓ Database connected (pool: %d-%d connections)",
                settings.database_pool_min_size, settings.database_pool_max_size)

    # Initialize agents with MCP tool access
    logger.info("Initializing Bedrock agents with Strands SDK...")

    _kyc_agent = KYCAddressAgent(settings=settings)
    logger.info("✓ KYC Agent initialized (model: %s)", settings.bedrock_kyc_model)

    _fin_agent = FinancialInclusionAgent(settings=settings)
    logger.info("✓ Financial Agent initialized (model: %s)", settings.bedrock_financial_model)

    _orchestrator = OrchestratorAgent(
        kyc_agent=_kyc_agent,
        fin_agent=_fin_agent,
        settings=settings,
    )
    logger.info("✓ Orchestrator Agent initialized (model: %s)", settings.bedrock_orchestrator_model)

    logger.info("="*60)
    logger.info("India Geo SaaS Platform READY")
    logger.info("  Agents: 3 (Orchestrator + KYC + Financial)")
    logger.info("  MCP: PostgreSQL connected to NeonDB")
    logger.info("  Database: 619,253 village records")
    logger.info("  Region: us-east-1 (Bedrock) / us-east-2 (NeonDB)")
    logger.info("="*60)

    yield

    # Shutdown
    logger.info("Shutting down India Geo SaaS Platform...")
    db_manager.close()
    logger.info("✓ Database connections closed")


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="India Geo SaaS Platform",
    description=(
        "Open Banking API Intelligence Platform for India's rural address "
        "resolution and financial inclusion scoring. Powered by Amazon Bedrock "
        "multi-agent system with AWS Strands Agents SDK."
    ),
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rate limiting middleware
app.add_middleware(RateLimitMiddleware)

# Register custom error handlers
register_error_handlers(app)


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Health check endpoint - verifies database and agent connectivity."""
    try:
        db_manager = get_db_manager()
        db_healthy = db_manager.health_check(max_retries=1)
    except Exception:
        db_healthy = False

    agents_available = _orchestrator is not None

    status = "healthy" if (db_healthy and agents_available) else "unhealthy"

    return HealthResponse(
        status=status,
        database_connected=db_healthy,
        agents_available=agents_available,
    )


@app.post("/api/v1/validate/address", response_model=AddressResponse, tags=["KYC"])
async def validate_address(request: AddressRequest):
    """
    KYC Address Validation - Validates an Indian address against 619K+ village records.

    Uses fuzzy matching to handle spelling variations and returns confidence scores.
    Classifies the location by RBI zone (rural/semi-urban/urban/metro).
    """
    import time
    start = time.time()

    if not _kyc_agent:
        raise HTTPException(status_code=503, detail="KYC Agent not initialized")

    try:
        # Build AddressInput from request
        address = AddressInput(
            village=request.village,
            state=request.state,
            pincode=request.pincode,
            district=request.district,
            subdistrict=request.subdistrict,
        )

        # Invoke KYC agent
        result = _kyc_agent.validate_address(address)

        processing_time = (time.time() - start) * 1000

        return AddressResponse(
            success=True,
            result=result,
            processing_time_ms=round(processing_time, 2),
            trace_id=str(uuid.uuid4()),
        )

    except ValueError as e:
        processing_time = (time.time() - start) * 1000
        return AddressResponse(
            success=False,
            result=None,
            processing_time_ms=round(processing_time, 2),
        )
    except Exception as e:
        logger.error("Address validation failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/score/district", response_model=ScoringResponse, tags=["Financial"])
async def score_district(request: ScoringRequest):
    """
    Financial Inclusion Scoring - Calculates inclusion score for a district.

    Returns composite score (0-1), PMJDY coverage, branch/ATM density,
    and expansion recommendations.
    """
    import time
    start = time.time()

    if not _fin_agent:
        raise HTTPException(status_code=503, detail="Financial Agent not initialized")

    try:
        score = _fin_agent.score_district(request.district, request.state)

        # Get unbanked zones if requested
        unbanked_zones = None
        if request.include_unbanked_zones:
            zones = _fin_agent.identify_unbanked_zones(
                request.state, threshold=request.unbanked_threshold
            )
            # Filter to just the requested district's zones
            unbanked_zones = [z for z in zones if z.district == request.district]

        processing_time = (time.time() - start) * 1000

        return ScoringResponse(
            success=True,
            inclusion_score=score,
            unbanked_zones=unbanked_zones,
            processing_time_ms=round(processing_time, 2),
            trace_id=str(uuid.uuid4()),
        )

    except ValueError as e:
        processing_time = (time.time() - start) * 1000
        return ScoringResponse(
            success=False,
            processing_time_ms=round(processing_time, 2),
        )
    except Exception as e:
        logger.error("District scoring failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/enrich/village", tags=["KYC"])
async def enrich_village(request: AddressRequest):
    """
    Village Profile Enrichment - Returns full village profile with geo hierarchy,
    RBI zone, and financial inclusion context.
    """
    if not _kyc_agent or not _fin_agent:
        raise HTTPException(status_code=503, detail="Agents not initialized")

    try:
        # Validate address first
        address = AddressInput(
            village=request.village,
            state=request.state,
            pincode=request.pincode,
            district=request.district,
            subdistrict=request.subdistrict,
        )
        validation = _kyc_agent.validate_address(address)

        # If valid, get financial context for the district
        financial_context = None
        if validation.is_valid and validation.matched_village:
            district = validation.matched_village.district_name
            try:
                financial_context = _fin_agent.score_district(district, request.state)
            except Exception:
                pass

        return {
            "success": True,
            "validation": validation.model_dump(),
            "financial_context": financial_context.model_dump() if financial_context else None,
            "trace_id": str(uuid.uuid4()),
        }

    except Exception as e:
        logger.error("Village enrichment failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/resolve/pincode", tags=["KYC"])
async def resolve_pincode(pincode: str):
    """
    Pincode Resolution - Resolves a 6-digit pincode to its full geo hierarchy.

    Returns: villages, sub-district, district, state, and coordinates.
    """
    if not _kyc_agent:
        raise HTTPException(status_code=503, detail="KYC Agent not initialized")

    try:
        result = _kyc_agent.resolve_pincode(pincode)
        return {"success": True, "data": result, "trace_id": str(uuid.uuid4())}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Pincode resolution failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/query", response_model=OrchestratorResponse, tags=["Orchestrator"])
async def natural_language_query(request: QueryRequest):
    """
    Natural Language Query - Routes banking queries to appropriate agents.

    Supports multi-turn conversations via session IDs. The orchestrator
    (Claude Opus 4.7) classifies intent and routes to KYC and/or Financial agents.
    """
    if not _orchestrator:
        raise HTTPException(status_code=503, detail="Orchestrator not initialized")

    try:
        response = _orchestrator.process_query(
            query=request.query,
            session_id=request.session_id,
            context=request.context,
        )
        return response

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Query processing failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Custom HTTP exception handler with standardized error format."""
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=f"HTTP_{exc.status_code}",
            message=exc.detail,
            status_code=exc.status_code,
        ).model_dump(mode="json"),
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler."""
    logger.error("Unhandled exception: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error="INTERNAL_ERROR",
            message="An internal error occurred. Please try again.",
            status_code=500,
        ).model_dump(mode="json"),
    )


# ---------------------------------------------------------------------------
# AgentCore Handler (for serverless deployment)
# ---------------------------------------------------------------------------


def handler(event, context):
    """
    AWS Lambda/AgentCore handler for serverless deployment.

    This function is called by AgentCore runtime when deployed.
    It wraps the FastAPI app for serverless execution.
    """
    from mangum import Mangum
    mangum_handler = Mangum(app)
    return mangum_handler(event, context)
