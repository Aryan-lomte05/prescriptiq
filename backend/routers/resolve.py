# routers/resolve.py
"""
POST /api/resolve — medicine names -> composition -> Jan Aushadhi equivalent -> prices.

Rules this endpoint enforces:
  * Never present a guess as fact. Uncertain readings come back with
    `resolution.needs_confirmation = true` and a list of `alternatives`.
  * A Jan Aushadhi product is only an equivalent when all ingredients and all
    strengths match in the same form and release type.
  * Prices are compared per tablet / per ml; savings are only computed when
    both prices are real (Jan Aushadhi "price pending" is never shown as ₹0).
  * Allergy alerts use fixed, non-clinical wording.
  * Runs entirely on local data. Nothing about the patient is sent anywhere.

Defined as a plain `def` so FastAPI runs it in a worker thread and the event
loop stays free for other requests.
"""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, HTTPException

from lib import drugdb
from lib.profile_checker import check_allergy_overlap
from lib.reference import JA_QUALITY_NOTE, check_interactions
from schemas import (
    AllergyAlert, BrandMatch, CompositionEntry, CostProjection, CostProjectionPeriod,
    DataSource, InteractionCheckResult, JanAushadhiResult, NPPAResult, ResolvedMedicine,
    ResolveRequest, ResolveResponse, ScheduleResult,
)

logger = logging.getLogger("prescriptiq.resolve")
router = APIRouter(prefix="/resolve", tags=["resolve"])

FREQ_MAP = {
    "OD": (1, (1, 0, 0, 0)), "QD": (1, (1, 0, 0, 0)), "BD": (2, (1, 0, 1, 0)),
    "BID": (2, (1, 0, 1, 0)), "TDS": (3, (1, 1, 1, 0)), "TID": (3, (1, 1, 1, 0)),
    "QID": (4, (1, 1, 1, 1)), "HS": (1, (0, 0, 0, 1)), "NOCTE": (1, (0, 0, 0, 1)),
    "SOS": (0, (0, 0, 0, 0)), "PRN": (0, (0, 0, 0, 0)),
}


def parse_schedule(frequency: str | None, duration: str | None) -> dict:
    days = None
    if duration:
        m = re.search(r"(\d+)\s*(d|day|days|w|wk|week|weeks|m|month|months)\b", duration.lower())
        if m:
            n, u = int(m.group(1)), m.group(2)[0]
            days = n * {"d": 1, "w": 7, "m": 30}[u]
    times, slots, as_needed = 1, (1, 0, 0, 0), False
    f = (frequency or "").strip().upper().replace(".", "")
    if f in FREQ_MAP:
        times, slots = FREQ_MAP[f]
        as_needed = times == 0
    elif re.fullmatch(r"\d+(\.\d+)?\s*-\s*\d+(\.\d+)?\s*-\s*\d+(\.\d+)?", f):
        parts = [float(x) for x in re.split(r"\s*-\s*", f)]
        slots = (int(parts[0] > 0), int(parts[1] > 0), int(parts[2] > 0), 0)
        times = max(1, round(sum(parts)))
    return {
        "times_per_day": times, "morning": bool(slots[0]), "afternoon": bool(slots[1]),
        "evening": bool(slots[2]), "bedtime": bool(slots[3]), "as_needed": as_needed,
        "duration_days": days, "food_instruction": None,
    }


def _projection(cmp_: dict | None, sched: dict) -> CostProjection | None:
    if not cmp_ or cmp_["unit"] != "unit" or sched["as_needed"]:
        return None
    per_day = sched["times_per_day"]
    b, g = cmp_["brand_per_unit"] * per_day, cmp_["generic_per_unit"] * per_day

    def period(d: int) -> CostProjectionPeriod:
        return CostProjectionPeriod(branded=round(b * d, 2), generic=round(g * d, 2),
                                    saving=round((b - g) * d, 2))
    course_days = sched["duration_days"]
    return CostProjection(
        projection_available=True,
        course=period(course_days) if course_days else None,
        monthly=period(30), three_months=period(90), six_months=period(180),
        duration_days=course_days,
    )


def _resolve_one(med, request: ResolveRequest) -> tuple[ResolvedMedicine, list[str]]:
    name = med.name_for_matching or med.name
    if med.brand_id:
        brand = drugdb.brand_by_id(med.brand_id)
        res = {"kind": "brand", "match": brand, "components": brand["components"] if brand else [],
               "alternatives": [], "needs_confirmation": False, "confidence": "high",
               "form": brand and brand["form"], "release": brand and brand["release"],
               "composition_key": brand and brand["composition_key"],
               "reason": "Picked by you."} if brand else drugdb.resolve(name, med.strength, med.form)
    else:
        res = drugdb.resolve(name, med.strength, med.form)

    brand = res["match"]
    comps = res["components"]
    comp_status = (brand or {}).get("composition_status", "complete")
    if comp_status == "check" and med.composition_confirmed:
        comp_status = "complete"

    # ---- Jan Aushadhi --------------------------------------------------------
    ja = JanAushadhiResult(found=False, not_found_reason="No Jan Aushadhi product with this exact composition.")
    cmp_ = None
    if res["kind"] != "unmatched" and comp_status != "truncated" and res.get("composition_key"):
        g = drugdb.find_generic(res["composition_key"], res.get("form"), res.get("release"))
        if g["status"] == "exact":
            p = g["product"]
            ja = JanAushadhiResult(
                found=True,
                match_status="exact" if comp_status == "complete" else "needs_strip_check",
                generic_name=p["name"], drug_code=p["code"], mrp_per_strip=p["mrp"],
                units_per_strip=int(p["pack_qty"]) if p["pack_qty"] and p["price_unit"] == "unit" else None,
                pack=p["pack"], form=p["form"], price_pending=p["price_pending"],
                price_per_unit=p["price_per_unit"], price_unit=p["price_unit"],
                availability_status="price_pending" if p["price_pending"] else "listed",
                quality_note=JA_QUALITY_NOTE,
                source=drugdb.metadata().get("ja_source", "PMBJP catalog"),
                not_found_reason=None,
            )
            if comp_status == "complete":
                cmp_ = drugdb.compare_prices(brand, p)
        elif g["status"] == "same_ingredients_different_strength":
            ja = JanAushadhiResult(
                found=False, match_status=g["status"],
                other_strengths=[o["name"] for o in g["others"]],
                not_found_reason="Jan Aushadhi lists these ingredients only in a different "
                                 "strength — not a direct swap. Ask your doctor or pharmacist.",
            )
    elif comp_status == "truncated":
        ja.not_found_reason = ("This medicine has more ingredients than our data lists, "
                               "so we cannot name an exact Jan Aushadhi match.")

    sched = parse_schedule(med.frequency, med.duration)
    same = None
    if brand and comp_status != "truncated":
        same = drugdb.same_composition(res["composition_key"], res.get("form"), res.get("release"),
                                       exclude_id=brand["id"])

    # ---- Allergy (patient-declared, never stored) ----------------------------
    alerts = []
    if request.allergy_profile and comps:
        raw = check_allergy_overlap([{"salt": c["salt"], "strength": c.get("strength") or ""} for c in comps],
                                    request.allergy_profile)
        alerts = [AllergyAlert(**a) for a in raw]

    composition = [CompositionEntry(salt=c["salt"].title(), strength=c.get("strength") or "") for c in comps]
    resolution = {
        "kind": res["kind"], "confidence": res["confidence"],
        "needs_confirmation": res["needs_confirmation"] or comp_status == "check",
        "reason": res["reason"], "composition_status": comp_status,
        "alternatives": [{"id": a["id"], "name": a["name"], "manufacturer": a["manufacturer"],
                          "composition": " + ".join(f"{c['salt'].title()} {c['strength'] or ''}".strip()
                                                    for c in a["components"]),
                          "mrp": a["mrp"], "pack": a["pack"]} for a in res["alternatives"]],
        "brand_id": brand["id"] if brand else None,
    }
    if comp_status == "check":
        resolution["strip_question"] = ("Does your strip list only these ingredients: "
                                        + ", ".join(c.salt for c in composition) + "?")

    out = ResolvedMedicine(
        input_name=med.name,
        brand_match_found=res["kind"] != "unmatched",
        brand_match=BrandMatch(
            match_found=res["kind"] != "unmatched",
            matched_name=(brand or {}).get("name") or (" + ".join(c.salt for c in composition)),
            match_score=1.0 if res["confidence"] == "high" else 0.7 if res["confidence"] == "medium" else 0.4
            if res["confidence"] == "low" else 0.0,
            confidence=res["confidence"],
            source=drugdb.metadata().get("brands_source", "Indian Medicine Dataset"),
            data_version=drugdb.metadata().get("built_at", ""),
        ),
        branded_price_per_strip=(brand or {}).get("mrp"),
        composition=composition,
        nppa=NPPAResult(found=False, source="NPPA ceiling prices are not loaded in this version."),
        jan_aushadhi=ja,
        cost_projection=_projection(cmp_, sched),
        allergy_alerts=alerts,
        schedule=ScheduleResult(**{**sched, "duration_days": sched["duration_days"] or 0}),
        resolution=resolution,
        price_comparison=cmp_,
        same_composition=same,
        form=res.get("form"),
    )
    return out, [c["salt"] for c in comps]


@router.post("", response_model=ResolveResponse)
def resolve_medicines(request: ResolveRequest):
    if not request.medicines:
        raise HTTPException(status_code=400, detail="At least one medicine is required")
    if len(request.medicines) > 25:
        raise HTTPException(status_code=400, detail="Too many medicines in one request (max 25)")

    results, salts = [], []
    for med in request.medicines:
        r, s = _resolve_one(med, request)
        results.append(r)
        salts.extend(s)

    meta = drugdb.metadata()
    return ResolveResponse(
        results=results,
        interaction_check=InteractionCheckResult(**check_interactions(salts)),
        data_sources=[
            DataSource(source=meta.get("brands_source", "Indian Medicine Dataset"),
                       version=f"{meta.get('brands_count', '?')} brands",
                       url="https://github.com/junioralive/Indian-Medicine-Dataset"),
            DataSource(source=meta.get("ja_source", "PMBJP Jan Aushadhi catalog"),
                       version=meta.get("ja_ingested_at", "")[:10],
                       url=meta.get("ja_source_url"), last_updated=meta.get("ja_ingested_at", "")[:10]),
        ],
    )


@router.get("/search")
def search_medicines(q: str = ""):
    """Autocomplete for manual entry: brand names with their composition."""
    return {"results": drugdb.autocomplete(q)}
