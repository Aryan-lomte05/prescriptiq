# routers/diagnostics.py
"""
POST /api/diagnostics

Takes a list of diagnostic test names (from OCR or manual entry) and returns
CGHS (Central Government Health Scheme) ceiling rates for each test.

This directly addresses the PS requirement for diagnostic panel transparency.
CGHS rates are the government-mandated maximum that empanelled labs can charge
CGHS beneficiaries — they serve as the authoritative public benchmark rate.

All data is sourced from the publicly available CGHS Rate List published by the
Ministry of Health and Family Welfare, Govt. of India.
"""
import logging
from fastapi import APIRouter, HTTPException

from schemas import DiagnosticsRequest, DiagnosticsResponse, DiagnosticTestResult
from lib.diagnostics import lookup_multiple_tests

logger = logging.getLogger("prescriptiq.diagnostics")
router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.post("", response_model=DiagnosticsResponse)
def lookup_diagnostics(request: DiagnosticsRequest):
    """
    POST /api/diagnostics

    Accepts a list of diagnostic test names from the prescription and returns
    CGHS ceiling rates for each one.

    Response includes:
      - Canonical CGHS test name
      - CGHS ceiling rate (INR)
      - Test category (Haematology, Biochemistry, Radiology, etc.)
      - Total panel cost at CGHS rates
      - Source citation and URL

    Tests not in the CGHS rate list return found=False with a clear explanation.
    """
    if not request.tests:
        raise HTTPException(status_code=400, detail="At least one test name is required")

    if len(request.tests) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 tests per request")

    raw_results = lookup_multiple_tests(request.tests)

    results = []
    total_cghs_cost = 0.0
    has_any_rate = False

    for raw in raw_results:
        result = DiagnosticTestResult(
            input_name=raw["name"],
            found=raw["found"],
            code=raw.get("code"),
            canonical_name=raw.get("name") if raw["found"] else None,
            cghs_ceiling_rate=raw.get("cghs_ceiling_rate"),
            unit=raw.get("unit"),
            category=raw.get("category"),
            match_score=raw.get("match_score", 0.0),
            source=raw.get("source", "CGHS Rate List 2023-24"),
            source_url=raw.get("source_url"),
            not_found_reason=raw.get("not_found_reason")
        )
        results.append(result)

        if raw["found"] and raw.get("cghs_ceiling_rate") is not None:
            total_cghs_cost += raw["cghs_ceiling_rate"]
            has_any_rate = True

    logger.info(
        f"[Diagnostics] Looked up {len(results)} tests. "
        f"Found: {sum(1 for r in results if r.found)}. "
        f"Total CGHS cost: ₹{total_cghs_cost:.0f}"
    )

    return DiagnosticsResponse(
        results=results,
        total_cghs_cost=round(total_cghs_cost, 2) if has_any_rate else None
    )
