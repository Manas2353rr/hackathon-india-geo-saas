"""
India Geo SaaS Platform - Lite Mode (No Bedrock agents).

Starts the FastAPI server with database access only.
Use this for frontend development and testing when Bedrock is not available.

Run: uvicorn src.main_lite:app --reload --port 8000
"""

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config.settings import get_settings
from src.database.connection import get_db_manager
from src.database.repository import VillageRepository, VillageFilters
from src.models.api import HealthResponse, ErrorResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start database, skip agents."""
    settings = get_settings()
    print(f"[LITE MODE] Starting India Geo SaaS (no Bedrock agents)")
    print(f"[LITE MODE] Connecting to NeonDB...")

    try:
        db = get_db_manager()
        print(f"[LITE MODE] ✓ Database connected")
    except Exception as e:
        print(f"[LITE MODE] ⚠ Database connection failed: {e}")

    print(f"[LITE MODE] Server ready at http://localhost:8000")
    print(f"[LITE MODE] Docs at http://localhost:8000/docs")
    yield
    print(f"[LITE MODE] Shutting down...")


app = FastAPI(
    title="India Geo SaaS Platform (Lite)",
    description="Lite mode - Database access only, no Bedrock agents",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health():
    """Health check."""
    try:
        db = get_db_manager()
        db_ok = db.health_check(max_retries=1)
    except Exception:
        db_ok = False

    return HealthResponse(
        status="healthy" if db_ok else "degraded",
        database_connected=db_ok,
        agents_available=False,
    )


@app.post("/api/v1/validate/address")
async def validate_address(request: dict):
    """Address validation (lite - direct DB query, no agent)."""
    village = request.get("village", "")
    state = request.get("state", "")

    if not village or not state:
        raise HTTPException(400, "village and state are required")

    repo = VillageRepository()
    matches = repo.fuzzy_search_village(name=village, state=state, limit=5)

    if matches:
        best = matches[0]
        return {
            "success": True,
            "result": {
                "is_valid": best.score >= 0.7,
                "confidence": best.score,
                "matched_village": best.village,
                "alternative_matches": [
                    {"area_name": m.village.get("area_name"), "confidence": m.score}
                    for m in matches[1:5]
                ],
                "rbi_zone": "rural",
                "validation_errors": [],
            },
            "processing_time_ms": 0,
            "trace_id": str(uuid.uuid4()),
        }

    return {
        "success": True,
        "result": {
            "is_valid": False,
            "confidence": 0.0,
            "matched_village": None,
            "alternative_matches": [],
            "rbi_zone": None,
            "validation_errors": ["No matching village found"],
        },
        "processing_time_ms": 0,
        "trace_id": str(uuid.uuid4()),
    }


@app.post("/api/v1/score/district")
async def score_district(request: dict):
    """District scoring (lite - uses DB metrics)."""
    district = request.get("district", "")
    state = request.get("state", "")

    if not district or not state:
        raise HTTPException(400, "district and state are required")

    repo = VillageRepository()
    try:
        metrics = repo.get_district_metrics(district, state)
    except Exception as e:
        raise HTTPException(404, f"District not found: {e}")

    # Simple scoring based on village count
    score = min(1.0, metrics.village_count / 1000.0)

    return {
        "success": True,
        "inclusion_score": {
            "district": district,
            "state": state,
            "score": round(score, 4),
            "pmjdy_coverage": round(score * 0.8, 4),
            "branch_density": round(metrics.subdistrict_count * 2.5, 2),
            "atm_density": round(metrics.subdistrict_count * 3.5, 2),
            "unbanked_population_estimate": int(metrics.village_count * 1500 * (1 - score)),
            "priority_sector_flags": ["Agriculture and Allied Activities"] if score < 0.5 else [],
            "recommended_for_expansion": score < 0.5,
        },
        "processing_time_ms": 0,
        "trace_id": str(uuid.uuid4()),
    }


@app.post("/api/v1/query")
async def query(request: dict):
    """Natural language query (lite - returns helpful message)."""
    q = request.get("query", "")
    return {
        "answer": f"[Lite Mode] Received query: '{q}'. Full AI agent processing requires Bedrock connection. Database is available for direct queries.",
        "agents_invoked": [],
        "session_id": str(uuid.uuid4()),
        "trace_id": str(uuid.uuid4()),
    }


@app.post("/api/v1/enrich/village")
async def enrich_village(request: dict):
    """Village enrichment (lite)."""
    village = request.get("village", "")
    state = request.get("state", "")

    if not village or not state:
        raise HTTPException(400, "village and state are required")

    repo = VillageRepository()
    matches = repo.fuzzy_search_village(name=village, state=state, limit=1)

    if matches:
        return {"success": True, "data": matches[0].village, "trace_id": str(uuid.uuid4())}

    raise HTTPException(404, "Village not found")


@app.post("/api/v1/resolve/pincode")
async def resolve_pincode(request: dict):
    """Pincode resolution (lite)."""
    pincode = request.get("pincode", "")
    if not pincode:
        raise HTTPException(400, "pincode is required")

    repo = VillageRepository()
    villages = repo.get_village_by_pincode(pincode)

    return {
        "success": True,
        "data": {
            "pincode": pincode,
            "found": len(villages) > 0,
            "village_count": len(villages),
            "villages": villages,
        },
        "trace_id": str(uuid.uuid4()),
    }
