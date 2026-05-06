"""
India Geo SaaS Platform — FastAPI Backend.

Single-file API with all routes, middleware, and startup logic.
Connects to NeonDB (HTTP API), serves the frontend, integrates agents.
"""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from backend.config import get_settings
from backend.database import get_db
from backend.services import (
    validate_address,
    resolve_pincode,
    score_district,
    process_query,
)

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s", settings.app_name, settings.app_version)
    db = get_db()
    if db.health_check():
        logger.info("Database connected.")
    else:
        logger.warning("Database unreachable at startup (will retry on requests).")
    yield
    logger.info("Shutting down.")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="India Geographic & Financial Inclusion SaaS API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Auth (simple API key)
# ---------------------------------------------------------------------------

VALID_API_KEYS = {"igsp-dev-key-2024-india-geo-saas"}


async def verify_api_key(request: Request):
    key = request.headers.get("X-API-Key")
    if not key or key not in VALID_API_KEYS:
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


# ---------------------------------------------------------------------------
# Request/Response Models
# ---------------------------------------------------------------------------

class AddressRequest(BaseModel):
    village: str = Field(..., min_length=1, max_length=200)
    state: str = Field(..., min_length=1, max_length=100)
    pincode: Optional[str] = None
    district: Optional[str] = None
    fuzzy_threshold: float = Field(0.3, ge=0.0, le=1.0)
    max_alternatives: int = Field(5, ge=1, le=10)

    @field_validator("pincode")
    @classmethod
    def check_pincode(cls, v):
        if v and (not v.isdigit() or len(v) != 6):
            raise ValueError("Pincode must be 6 digits.")
        return v


class PincodeRequest(BaseModel):
    pincode: str = Field(..., min_length=6, max_length=6)


class DistrictScoreRequest(BaseModel):
    district: str = Field(..., min_length=1)
    state: str = Field(..., min_length=1)
    include_pmjdy: bool = True
    include_unbanked_zones: bool = True


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    session_id: Optional[str] = None


class VillageEnrichRequest(BaseModel):
    village: str = Field(..., min_length=1)
    state: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    return {"service": settings.app_name, "version": settings.app_version, "docs": "/docs"}


@app.get("/health")
async def health():
    db = get_db()
    db_ok = db.health_check()
    return {
        "status": "healthy" if db_ok else "degraded",
        "database_connected": db_ok,
        "agents_available": True,
        "cache_connected": False,
    }


@app.post("/api/v1/validate/address", dependencies=[Depends(verify_api_key)])
async def api_validate_address(req: AddressRequest):
    result = validate_address(
        village=req.village,
        state=req.state,
        pincode=req.pincode,
        district=req.district,
        fuzzy_threshold=req.fuzzy_threshold,
        max_alternatives=req.max_alternatives,
    )
    return {"success": True, **result}


@app.post("/api/v1/resolve/pincode", dependencies=[Depends(verify_api_key)])
async def api_resolve_pincode(req: PincodeRequest):
    result = resolve_pincode(req.pincode)
    return {"success": True, **result}


@app.post("/api/v1/score/district", dependencies=[Depends(verify_api_key)])
async def api_score_district(req: DistrictScoreRequest):
    result = score_district(
        district=req.district,
        state=req.state,
        include_pmjdy=req.include_pmjdy,
        include_unbanked_zones=req.include_unbanked_zones,
    )
    return {"success": True, **result}


@app.post("/api/v1/query", dependencies=[Depends(verify_api_key)])
async def api_query(req: QueryRequest):
    result = process_query(query=req.query, session_id=req.session_id)
    return {"success": True, **result}


@app.post("/api/v1/enrich/village", dependencies=[Depends(verify_api_key)])
async def api_enrich_village(req: VillageEnrichRequest):
    from backend.repository import get_repository
    start = time.time()
    repo = get_repository()
    matches = repo.fuzzy_search(name=req.village, state=req.state, limit=5, threshold=0.3)
    elapsed = round((time.time() - start) * 1000, 2)
    return {
        "success": True,
        "village": req.village,
        "state": req.state,
        "matches": matches,
        "processing_time_ms": elapsed,
    }
