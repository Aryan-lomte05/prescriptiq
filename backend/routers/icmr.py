# routers/icmr.py
"""
POST /api/icmr/guidelines

Accepts a list of resolved active ingredient or medicine names and returns
ICMR-NIN 2024 dietary and lifestyle co-prescription guidance for each
matched therapeutic drug class.

This addresses the patient-empowerment requirement: when a prescription
contains medicines from a known class (anti-diabetic, statin, antihypertensive,
etc.), the Transparency Card automatically surfaces official ICMR-NIN dietary
and lifestyle advice alongside price transparency information.

All data is sourced from the publicly available ICMR-NIN Dietary Guidelines
for Indians 2024 (National Institute of Nutrition, Hyderabad).
"""
import logging
from fastapi import APIRouter, HTTPException

from schemas import IcmrRequest, IcmrResponse, IcmrGuideline, IcmrDiet, IcmrLifestyle
from lib.icmr_lookup import get_guidelines_for_medicines

logger = logging.getLogger("prescriptiq.icmr")
router = APIRouter(prefix="/icmr", tags=["icmr"])


@router.post("/guidelines", response_model=IcmrResponse)
def get_icmr_guidelines(request: IcmrRequest):
    """
    POST /api/icmr/guidelines

    Accepts a list of resolved medicine/ingredient names and returns
    ICMR-NIN 2024 dietary and lifestyle guideline cards for each matched
    therapeutic drug class. Cards are deduplicated per drug class.

    Response includes:
      - Guideline card per matched drug class (deduplicated)
      - Diet section: recommended foods, foods to avoid, meal timing
      - Lifestyle section: exercise, sleep, stress guidance
      - ICMR-NIN 2024 chapter reference and source citation
      - Mandatory disclaimer (never replaced with LLM-generated text)

    Returns an empty guidelines list if no medicines match any drug class.
    Never raises for unrecognised medicine names — silently returns empty.
    """
    if not request.medicines:
        return IcmrResponse(guidelines=[])

    if len(request.medicines) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 medicines per request")

    # get_guidelines_for_medicines never raises — returns [] on any error
    raw_guidelines = get_guidelines_for_medicines(request.medicines)

    guidelines = []
    for raw in raw_guidelines:
        try:
            diet_raw = raw.get("diet", {})
            lifestyle_raw = raw.get("lifestyle", {})

            guideline = IcmrGuideline(
                drug_class=raw["drug_class"],
                title=raw["title"],
                summary=raw["summary"],
                diet=IcmrDiet(
                    recommended=diet_raw.get("recommended", []),
                    avoid=diet_raw.get("avoid", []),
                    meal_timing=diet_raw.get("meal_timing", "")
                ),
                lifestyle=IcmrLifestyle(
                    exercise=lifestyle_raw.get("exercise", ""),
                    sleep=lifestyle_raw.get("sleep", ""),
                    stress=lifestyle_raw.get("stress", "")
                ),
                icmr_reference=raw.get("icmr_reference", "ICMR-NIN Dietary Guidelines for Indians 2024"),
                source=raw.get("source", "National Institute of Nutrition (ICMR), Hyderabad"),
                source_url=raw.get("source_url", "https://www.nin.res.in/downloads/DietaryGuidelinesforIndians2024.pdf"),
                matched_medicine=raw.get("matched_medicine", "")
            )
            guidelines.append(guideline)
        except Exception as exc:
            # Skip malformed records — never let one bad guideline break the whole response
            logger.warning(f"[ICMR] Skipping malformed guideline record for '{raw.get('drug_class', '?')}': {exc}")
            continue

    logger.info(
        f"[ICMR] Looked up {len(request.medicines)} medicines. "
        f"Matched {len(guidelines)} drug class guideline(s)."
    )

    return IcmrResponse(guidelines=guidelines)
