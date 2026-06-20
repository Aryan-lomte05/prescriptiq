# lib/pricing.py
"""
NPPA ceiling price lookup + cost projection math.

Data source: NPPA IPDMS Schedule-I (March 2025, 935 formulations)
             nppaipdms.gov.in

Every price figure returned carries source citation and version date
(CLAUDE.md §Core Legal Constraints #1, Requirements.md FR-05b/d).

Cost projections are pure math — no AI inference.
Real-world equivalents are hardcoded strings (per System.md §5).
"""
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Optional
from rapidfuzz import fuzz

logger = logging.getLogger("prescriptiq.pricing")

DB_DIR = Path("data")

# ---------------------------------------------------------------------------
# Real-world saving equivalents (hardcoded — System.md §5)
# Sorted ascending by rupee amount
# ---------------------------------------------------------------------------
REAL_WORLD_EQUIVALENTS = [
    (300,   "a week's worth of vegetables for a family of four"),
    (500,   "one month of school fees"),
    (800,   "two months of a child's milk supply"),
    (1200,  "one LPG cylinder refill"),
    (2000,  "two months of a child's school bus pass"),
    (3000,  "three months of a child's school bus pass"),
    (5000,  "a family's monthly grocery budget"),
    (7500,  "three months of electricity bills for a small home"),
    (10000, "six months of electricity bills for a small home"),
    (15000, "one year of a child's school uniform and stationery"),
]

# NPPA data version metadata (Requirements.md FR-05b, DR-03)
NPPA_METADATA = {
    "source": "NPPA IPDMS Schedule-I",
    "version": "March 2025",
    "url": "https://nppaipdms.gov.in",
    "last_updated": "2025-03-25",
    "formulations_covered": 935
}

JA_METADATA = {
    "source": "PMBJP Jan Aushadhi Catalog",
    "version": "2025",
    "url": "https://janaushadhi.gov.in",
    "last_updated": "2025-01-01"
}

MEDICINES_METADATA = {
    "source": "Indian Medicine Dataset v2.1",
    "version": "v2.1",
    "url": "https://github.com/junioralive/Indian-Medicine-Dataset",
    "last_updated": "2024-12-01"
}


# ---------------------------------------------------------------------------
# Data loader
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _load_nppa_db() -> list[dict]:
    """Loads and caches NPPA ceiling price data."""
    path = DB_DIR / "nppa_prices.json"
    if not path.exists():
        logger.error(f"NPPA DB not found at {path}")
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    entries = data.get("nppa_prices", data) if isinstance(data, dict) else data
    logger.info(f"[Pricing] Loaded {len(entries)} NPPA entries")
    return entries


# ---------------------------------------------------------------------------
# NPPA lookup
# ---------------------------------------------------------------------------

def lookup_nppa_price(
    salt_normalized: str,
    strength: Optional[str] = None,
    form: Optional[str] = None
) -> dict:
    """
    Looks up the NPPA Schedule-I ceiling price for a drug formulation.

    Matching: fuzzy salt match + optional strength/form refinement.
    Returns ceiling_price_per_unit (not per strip — units_per_strip varies).

    Per Requirements.md FR-05:
    - Returns ceiling price with source doc date and notification ref
    - Explicitly states "Not in current Schedule-I dataset" when not found

    Returns:
        {
            "found": bool,
            "ceiling_price_per_unit": float | None,
            "ceiling_price_per_strip": float | None,  # if units_per_strip known
            "notification": str | None,
            "effective_date": str | None,
            "source": str,
            "not_found_reason": str | None
        }
    """
    nppa_db = _load_nppa_db()
    if not nppa_db:
        return _nppa_not_found()

    import re
    # Strip parenthetical concentration notation: "Ambroxol (15mg/5ml)" → "Ambroxol"
    query_salt = re.sub(r"\s*\(.*?\)", "", salt_normalized).lower().strip()
    strength_digits = re.sub(r"[^0-9.]", "", strength or "")
    # If strength is in X/Y liquid format (e.g. "100Mg/5Ml"), use only X for matching
    if "/" in strength_digits:
        strength_digits = strength_digits.split("/")[0]

    best_match = None
    best_score = 0

    for entry in nppa_db:
        entry_salt = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower().strip()
        if not entry_salt:
            continue

        # Salt similarity
        salt_score = fuzz.token_sort_ratio(query_salt, entry_salt)
        if salt_score < 80:  # Raised from 70 (Bug M fix) — reduces wrong-family ceiling price matches
            continue

        # Strength refinement
        import re as _re
        entry_strength_digits = _re.sub(r"[^0-9.]", "", entry.get("strength", "") or "")
        strength_bonus = 20 if (strength_digits and entry_strength_digits and
                                 strength_digits == entry_strength_digits) else 0

        # Form refinement
        entry_form = (entry.get("form") or "").lower()
        form_bonus = 10 if (form and entry_form and form.lower() in entry_form) else 0

        total = salt_score + strength_bonus + form_bonus
        if total > best_score:
            best_score = total
            best_match = entry

    if best_match and best_score >= 70:
        cpu = best_match.get("ceiling_price_per_unit")
        # Use units_per_strip from NPPA entry data, fallback to 15 (realistic Indian strip size)
        # Previously hardcoded to 10 for all drugs — causing wrong cost projections (Bug N fix)
        units = int(best_match.get("units_per_strip") or 15)
        cps = round(cpu * units, 2) if cpu else None

        logger.info(
            f"[Pricing] NPPA match: '{salt_normalized}' → ₹{cpu}/unit "
            f"(score={best_score}, notif={best_match.get('notification_number')})"
        )
        return {
            "found": True,
            "ceiling_price_per_unit": cpu,
            "ceiling_price_per_strip": cps,
            "notification": best_match.get("notification_number"),
            "effective_date": best_match.get("effective_date"),
            "source": best_match.get("source", NPPA_METADATA["source"]),
            "not_found_reason": None,
            **NPPA_METADATA
        }

    logger.info(f"[Pricing] No NPPA entry for '{salt_normalized}'")
    return _nppa_not_found()


def _nppa_not_found() -> dict:
    """Standard 'not found' response per Requirements.md FR-05."""
    return {
        "found": False,
        "ceiling_price_per_unit": None,
        "ceiling_price_per_strip": None,
        "notification": None,
        "effective_date": None,
        "source": NPPA_METADATA["source"],
        "not_found_reason": "Not in current Schedule-I dataset (NPPA IPDMS March 2025).",
        **NPPA_METADATA
    }


# ---------------------------------------------------------------------------
# Cost projection
# ---------------------------------------------------------------------------

def calculate_cost_projection(
    branded_price_per_strip: float,
    generic_price_per_strip: float,
    units_per_strip: int,
    doses_per_day: float,
    course_days: int
) -> dict:
    """
    Calculates branded vs. generic cost for course / 30 / 90 / 180 days.
    Pure math. No inference. (System.md §5)

    Args:
        branded_price_per_strip: Price of one branded strip (INR)
        generic_price_per_strip: Jan Aushadhi MRP per strip (INR)
        units_per_strip: Number of tablets/capsules per strip
        doses_per_day: Times per day the medicine is taken
        course_days: Duration of the prescribed course

    Returns:
        Dict with course/monthly/three_months/six_months projections + humanized saving
    """
    if generic_price_per_strip == 0.0 or generic_price_per_strip is None:
        return {
            "projection_available": False,
            "reason": "price_not_listed",
            "message": "Jan Aushadhi equivalent found but price not in current dataset.",
        }

    if units_per_strip <= 0:
        units_per_strip = 10
    if course_days <= 0:
        course_days = 1

    total_doses_course = doses_per_day * course_days
    strips_course = total_doses_course / units_per_strip

    branded_course = round(strips_course * branded_price_per_strip, 2)
    generic_course = round(strips_course * generic_price_per_strip, 2)

    # Daily rates for projections
    daily_branded = branded_course / course_days
    daily_generic = generic_course / course_days

    def period(days: int) -> dict:
        b = round(daily_branded * days, 2)
        g = round(daily_generic * days, 2)
        return {"branded": b, "generic": g, "saving": round(b - g, 2)}

    saving_6m = period(180)["saving"]

    return {
        "course": {"branded": branded_course, "generic": generic_course,
                   "saving": round(branded_course - generic_course, 2)},
        "monthly": period(30),
        "three_months": period(90),
        "six_months": period(180),
        "real_world_equivalent": humanize_saving(saving_6m),
        "duration_days": course_days
    }


def humanize_saving(amount_inr: float) -> str:
    """
    Converts a rupee saving amount to a relatable real-world equivalent.
    Uses the closest match from the hardcoded equivalents table (System.md §5).

    Example: 627.0 → "≈ one month of school fees"
    """
    if amount_inr <= 0:
        return "No saving over generic route for this duration"
    closest = min(REAL_WORLD_EQUIVALENTS, key=lambda x: abs(x[0] - amount_inr))
    return f"≈ {closest[1]}"


def get_data_sources() -> list[dict]:
    """Returns the list of data source metadata for the disclaimer block."""
    return [MEDICINES_METADATA, NPPA_METADATA, JA_METADATA]
