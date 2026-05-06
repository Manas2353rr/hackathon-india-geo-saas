"""
Business logic services — KYC validation, financial scoring, orchestrator.
"""

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from rapidfuzz import fuzz

from backend.repository import get_repository

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# RBI Zone Classification
# ---------------------------------------------------------------------------

METRO_DISTRICTS = frozenset([
    "Mumbai", "Mumbai Suburban", "Delhi", "Bengaluru Urban", "Bangalore Urban",
    "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad",
    "Surat", "Jaipur", "Lucknow", "Kanpur Nagar", "Nagpur",
    "Indore", "Thane", "Bhopal", "Patna", "Vadodara",
])

URBAN_DISTRICTS = frozenset([
    "Dehradun", "Gorakhpur", "Aligarh", "Jalandhar", "Kota",
    "Guwahati", "Chandigarh", "Thiruvananthapuram", "Tiruchirappalli",
    "Bareilly", "Moradabad", "Mysuru", "Mysore", "Gwalior",
    "Jabalpur", "Salem", "Warangal", "Guntur", "Noida", "Jamshedpur",
])


def classify_rbi_zone(district: str) -> str:
    if district in METRO_DISTRICTS:
        return "metro"
    if district in URBAN_DISTRICTS:
        return "urban"
    return "rural"


# ---------------------------------------------------------------------------
# KYC Address Validation Service
# ---------------------------------------------------------------------------


def validate_address(
    village: str,
    state: str,
    pincode: Optional[str] = None,
    district: Optional[str] = None,
    fuzzy_threshold: float = 0.3,
    max_alternatives: int = 5,
) -> Dict[str, Any]:
    """Validate an address via fuzzy matching against the village DB."""
    start = time.time()
    repo = get_repository()

    matches = repo.fuzzy_search(
        name=village, state=state, limit=max_alternatives, threshold=fuzzy_threshold
    )

    # Boost matches that also match pincode/district
    if pincode and matches:
        for m in matches:
            if m.get("pincode") == pincode:
                m["score"] = min(1.0, float(m.get("score", 0)) + 0.15)
    if district and matches:
        for m in matches:
            if (m.get("district_name") or "").lower() == district.lower():
                m["score"] = min(1.0, float(m.get("score", 0)) + 0.10)

    # Sort by score desc
    matches.sort(key=lambda m: float(m.get("score", 0)), reverse=True)

    if not matches:
        return {
            "is_valid": False,
            "confidence": 0.0,
            "matched_village": None,
            "alternative_matches": [],
            "rbi_zone": None,
            "validation_errors": ["No matching village found."],
            "processing_time_ms": _elapsed(start),
        }

    best = matches[0]
    confidence = round(float(best.get("score", 0)), 4)
    is_valid = confidence >= 0.7

    return {
        "is_valid": is_valid,
        "confidence": confidence,
        "matched_village": _village_response(best),
        "alternative_matches": [_village_response(m) for m in matches[1:]],
        "rbi_zone": classify_rbi_zone(best.get("district_name", "")),
        "validation_errors": [],
        "processing_time_ms": _elapsed(start),
    }


def resolve_pincode(pincode: str) -> Dict[str, Any]:
    """Resolve pincode to geographic hierarchy."""
    start = time.time()
    repo = get_repository()
    villages = repo.get_by_pincode(pincode)

    if not villages:
        return {
            "pincode": pincode, "found": False, "village_count": 0,
            "villages": [], "processing_time_ms": _elapsed(start),
        }

    first = villages[0]
    return {
        "pincode": pincode,
        "found": True,
        "village_count": len(villages),
        "villages": [v.get("area_name", "") for v in villages],
        "subdistrict": first.get("subdistrict_name"),
        "district": first.get("district_name"),
        "state": first.get("state_name"),
        "processing_time_ms": _elapsed(start),
    }


# ---------------------------------------------------------------------------
# Financial Inclusion Scoring Service
# ---------------------------------------------------------------------------

POP_PER_VILLAGE = 1500
BASELINE_BRANCH = 15.0
BASELINE_ATM = 22.0


def score_district(
    district: str, state: str,
    include_pmjdy: bool = True,
    include_unbanked_zones: bool = True,
) -> Dict[str, Any]:
    """Score a district's financial inclusion."""
    start = time.time()
    repo = get_repository()

    metrics = repo.get_district_metrics(district, state)
    vc = int(metrics.get("village_count", 0))

    if vc == 0:
        return {
            "district": district, "state": state,
            "error": "District not found",
            "processing_time_ms": _elapsed(start),
        }

    sc = int(metrics.get("subdistrict_count", 0))
    pc = int(metrics.get("has_pincode_count", 0))
    cc = int(metrics.get("has_coordinates_count", 0))
    population = vc * POP_PER_VILLAGE

    # Branch density per 100k
    est_branches = sc * 2.5 * (0.5 + (pc / vc) * 0.5)
    branch_density = (est_branches / population) * 100000

    # ATM density per 100k
    est_atms = sc * 3.5 * (pc / vc) * (0.7 + (cc / vc) * 0.3)
    atm_density = (est_atms / population) * 100000

    # PMJDY coverage estimate
    pmjdy = min(1.0, (pc / vc) * 0.6 + (cc / vc) * 0.4)

    # Composite score
    composite = round(
        0.4 * min(1.0, branch_density / (BASELINE_BRANCH * 2))
        + 0.3 * min(1.0, atm_density / (BASELINE_ATM * 2))
        + 0.3 * pmjdy,
        4,
    )

    unbanked_pop = int(population * (1.0 - pmjdy))
    recommended = composite < 0.5

    flags = []
    if composite < 0.7:
        flags += ["Agriculture and Allied Activities", "MSME"]
    if composite < 0.5:
        flags += ["Housing (Weaker Sections)", "Social Infrastructure"]

    return {
        "district": district,
        "state": state,
        "inclusion_score": composite,
        "pmjdy_coverage": round(pmjdy, 4),
        "branch_density": round(branch_density, 4),
        "atm_density": round(atm_density, 4),
        "unbanked_population_estimate": unbanked_pop,
        "recommended_for_expansion": recommended,
        "priority_sector_flags": flags,
        "processing_time_ms": _elapsed(start),
    }


# ---------------------------------------------------------------------------
# Orchestrator Service
# ---------------------------------------------------------------------------

KYC_KEYWORDS = {"address", "validate", "pincode", "village", "resolve", "kyc", "fuzzy", "verify", "locate"}
FIN_KEYWORDS = {"inclusion", "score", "unbanked", "bank", "financial", "pmjdy", "expansion", "branch", "atm", "ranking"}


def process_query(
    query: str,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Route a natural language query to the right service."""
    start = time.time()
    sid = session_id or str(uuid.uuid4())
    words = set(query.lower().split())

    kyc_match = words & KYC_KEYWORDS
    fin_match = words & FIN_KEYWORDS

    agents_invoked = []
    parts = []

    if kyc_match or (not kyc_match and not fin_match):
        result = _handle_kyc_query(query)
        if result:
            parts.append(result)
            agents_invoked.append("kyc_address_agent")

    if fin_match or (not kyc_match and not fin_match):
        result = _handle_financial_query(query)
        if result:
            parts.append(result)
            agents_invoked.append("financial_inclusion_agent")

    answer = "\n\n".join(parts) if parts else (
        "I couldn't find specific results. Try including a village name, "
        "pincode, district, or state in your query."
    )

    return {
        "answer": answer,
        "agents_invoked": agents_invoked,
        "session_id": sid,
        "processing_time_ms": _elapsed(start),
    }


def _handle_kyc_query(query: str) -> Optional[str]:
    """Extract village/state from query and validate."""
    repo = get_repository()
    # Simple extraction: use the query as a fuzzy search term
    matches = repo.fuzzy_search(name=query, limit=3, threshold=0.2)
    if not matches:
        return None

    lines = ["**Address Validation Results:**"]
    for m in matches:
        score = round(float(m.get("score", 0)) * 100, 1)
        lines.append(
            f"- {m.get('area_name')} ({m.get('district_name')}, "
            f"{m.get('state_name')}) — {score}% match"
        )
    return "\n".join(lines)


def _handle_financial_query(query: str) -> Optional[str]:
    """Extract district/state and score."""
    repo = get_repository()
    # Try to find a district mentioned in the query
    matches = repo.fuzzy_search(name=query, limit=1, threshold=0.2)
    if not matches:
        return None

    best = matches[0]
    district = best.get("district_name", "")
    state = best.get("state_name", "")

    result = score_district(district, state)
    if "error" in result:
        return None

    return (
        f"**Financial Inclusion — {district}, {state}:**\n"
        f"- Inclusion Score: {result['inclusion_score']}\n"
        f"- PMJDY Coverage: {round(result['pmjdy_coverage'] * 100, 1)}%\n"
        f"- Recommended for Expansion: {'Yes' if result['recommended_for_expansion'] else 'No'}"
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _village_response(v: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "village_code": v.get("village_code", ""),
        "area_name": v.get("area_name", ""),
        "confidence": round(float(v.get("score", 0)), 4),
        "state_name": v.get("state_name", ""),
        "district_name": v.get("district_name", ""),
        "subdistrict_name": v.get("subdistrict_name", ""),
        "pincode": v.get("pincode"),
        "latitude": v.get("latitude"),
        "longitude": v.get("longitude"),
    }


def _elapsed(start: float) -> float:
    return round((time.time() - start) * 1000, 2)
