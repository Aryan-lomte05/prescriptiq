# routers/resolve.py
"""
POST /api/resolve — medicine names -> composition -> Jan Aushadhi equivalent -> prices.

Rules this endpoint enforces:
  * Never present a guess as fact. Uncertain readings come back with
    `resolution.needs_confirmation = true`, a `confirm_reason` code and,
    where useful, `alternatives` to pick from.
  * A Jan Aushadhi product is only an equivalent when all ingredients and all
    strengths match in the same form and release type.
  * Prices are compared per tablet / per ml; savings are only computed when
    both prices are real (Jan Aushadhi "price pending" is never shown as ₹0).
  * Cost is only projected when the dose is written on the prescription —
    never assumed.
  * Runs entirely on local data. Nothing about the patient is sent anywhere.

Defined as a plain `def` so FastAPI runs it in a worker thread and the event
loop stays free for other requests.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException

from lib import drugdb
from lib.profile_checker import check_allergy_overlap
from lib.reference import check_interactions
from schemas import (
    AllergyAlert, CompositionEntry, CostPeriod, CostProjection, DataSource, InteractionCheck,
    JanAushadhiResult, ResolvedMedicine, ResolveRequest, ResolveRequestMedicine, ResolveResponse,
    Resolution,
)

router = APIRouter(prefix="/resolve", tags=["resolve"])

MAX_MEDICINES = 25
DOSES = {"OD": 1, "QD": 1, "HS": 1, "NOCTE": 1, "BD": 2, "BID": 2, "TDS": 3, "TID": 3, "QID": 4}
AS_NEEDED = {"SOS", "PRN"}
PATTERN = re.compile(r"\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?){2,3}")
DURATION = re.compile(r"(\d+)\s*(d|day|days|w|wk|wks|week|weeks|m|mo|month|months)\b")


def doses_per_day(frequency: str | None) -> float | None:
    """Units per day as written ('1-0-1' -> 2, 'BD' -> 2, '½-0-½' style '0.5-0-0.5' -> 1).
    None when not written or 'as needed' — the cost is then not projected."""
    f = (frequency or "").strip().upper()
    if PATTERN.fullmatch(f):
        total = sum(float(x) for x in re.split(r"\s*-\s*", f))
        return total or None
    f = f.replace(".", "")
    if f in AS_NEEDED:
        return None
    return DOSES.get(f)


def course_days(duration: str | None) -> int | None:
    m = DURATION.search((duration or "").lower())
    if not m:
        return None
    return int(m.group(1)) * {"d": 1, "w": 7, "m": 30}[m.group(2)[0]]


def _projection(cmp_: dict | None, per_day: float | None, days: int | None) -> CostProjection | None:
    if not cmp_ or cmp_["unit"] != "unit" or not per_day:
        return None
    b, g = cmp_["brand_per_unit"] * per_day, cmp_["generic_per_unit"] * per_day

    def period(d: int) -> CostPeriod:
        return CostPeriod(branded=round(b * d, 2), generic=round(g * d, 2), saving=round((b - g) * d, 2))

    return CostProjection(doses_per_day=max(1, round(per_day)), monthly=period(30),
                          course=period(days) if days else None, course_days=days)


def _match(med: ResolveRequestMedicine) -> tuple[dict, str | None]:
    """drugdb resolution, honouring an explicit pick. Returns (resolution, override_reason)."""
    if med.brand_id:
        brand = drugdb.brand_by_id(med.brand_id)
        if brand:
            return {"kind": "brand", "match": brand, "components": brand["components"],
                    "alternatives": [], "needs_confirmation": False, "confidence": "high",
                    "confirm_reason": "picked", "form": brand["form"], "release": brand["release"],
                    "composition_key": brand["composition_key"]}, "picked"
    return drugdb.resolve(med.name, med.strength, med.form), None


def _composition_text(components: list[dict]) -> str:
    return " + ".join(f"{c['salt'].title()} {c.get('strength') or ''}".strip() for c in components)


def _resolve_one(med: ResolveRequestMedicine, allergy_profile: list[str]) -> tuple[ResolvedMedicine, list[str]]:
    res, picked = _match(med)
    brand = res["match"]
    comps = res["components"]

    status = (brand or {}).get("composition_status", "complete")
    if status == "check" and med.composition_confirmed:
        status = "complete"

    # ---- Jan Aushadhi --------------------------------------------------------
    ja = JanAushadhiResult(match_status="none")
    cmp_ = None
    if res["kind"] == "unmatched" or not res.get("composition_key"):
        ja = JanAushadhiResult(match_status="not_checked")
    elif status == "truncated":
        ja = JanAushadhiResult(match_status="not_checked")
    else:
        g = drugdb.find_generic(res["composition_key"], res.get("form"), res.get("release"))
        if g["status"] == "exact":
            p = g["product"]
            ja = JanAushadhiResult(
                match_status="exact" if status == "complete" else "needs_strip_check",
                name=p["name"], code=p["code"], mrp=p["mrp"], pack=p["pack"],
                price_pending=p["price_pending"], price_per_unit=p["price_per_unit"],
                price_unit=p["price_unit"],
            )
            if status == "complete":
                cmp_ = drugdb.compare_prices(brand, p)
        elif g["status"] == "same_ingredients_different_strength":
            ja = JanAushadhiResult(match_status="different_strength",
                                   other_strengths=[o["name"] for o in g["others"]])

    same = None
    if brand and status != "truncated" and res.get("composition_key"):
        same = drugdb.same_composition(res["composition_key"], res.get("form"), res.get("release"),
                                       exclude_id=brand["id"])

    # ---- Allergy (patient-declared, used for this request only) ---------------
    alerts = []
    if allergy_profile and comps:
        raw = check_allergy_overlap([{"salt": c["salt"]} for c in comps], allergy_profile)
        alerts = [AllergyAlert(composition=a["composition"].title(),
                               declared_sensitivity=a["declared_sensitivity"]) for a in raw]

    needs = res["needs_confirmation"] or status == "check"
    reason = picked or res.get("confirm_reason", "none")
    if not res["needs_confirmation"] and status == "check":
        reason = "none"   # the strip-check is signalled by composition_status

    resolution = Resolution(
        kind=res["kind"], confidence=res["confidence"], needs_confirmation=needs,
        confirm_reason=reason, composition_status=status,
        matched_name=(brand or {}).get("name"), manufacturer=(brand or {}).get("manufacturer"),
        brand_id=(brand or {}).get("id"),
        alternatives=[{"id": a["id"], "name": a["name"], "manufacturer": a["manufacturer"],
                       "composition": _composition_text(a["components"]),
                       "mrp": a["mrp"], "pack": a["pack"]} for a in res["alternatives"]],
    )

    out = ResolvedMedicine(
        input_name=med.name,
        resolution=resolution,
        composition=[CompositionEntry(salt=c["salt"].title(), strength=c.get("strength") or "")
                     for c in comps],
        form=res.get("form"),
        brand_mrp=(brand or {}).get("mrp"),
        brand_pack=(brand or {}).get("pack"),
        brand_price_per_unit=(brand or {}).get("price_per_unit"),
        price_unit=(brand or {}).get("price_unit"),
        jan_aushadhi=ja,
        price_comparison=cmp_,
        same_composition=same,
        cost_projection=_projection(cmp_, doses_per_day(med.frequency), course_days(med.duration)),
        allergy_alerts=alerts,
    )
    return out, [c["salt"] for c in comps]


@router.post("", response_model=ResolveResponse)
def resolve_medicines(request: ResolveRequest):
    if not request.medicines:
        raise HTTPException(status_code=400, detail="At least one medicine is required")
    if len(request.medicines) > MAX_MEDICINES:
        raise HTTPException(status_code=400, detail=f"Too many medicines in one request (max {MAX_MEDICINES})")

    results, salts = [], []
    for med in request.medicines:
        r, s = _resolve_one(med, request.allergy_profile)
        results.append(r)
        salts.extend(s)

    meta = drugdb.metadata()
    return ResolveResponse(
        results=results,
        interactions=InteractionCheck(**check_interactions(salts)),
        sources=[
            DataSource(name="A-Z Medicine Dataset of India",
                       detail=f"{int(meta.get('brands_count', 0)):,} brands with MRP and pack size",
                       url="https://www.kaggle.com/datasets/shudhanshusingh/az-medicine-dataset-of-india"),
            DataSource(name="PMBJP Jan Aushadhi product list",
                       detail=f"{int(meta.get('ja_count', 0)):,} products, fetched "
                              f"{(meta.get('ja_ingested_at') or '')[:10]}",
                       url=meta.get("ja_source_url") or "https://janaushadhi.gov.in"),
        ],
    )


@router.get("/search")
def search_medicines(q: str = ""):
    """Autocomplete for manual entry: brand names with their composition."""
    return {"results": drugdb.autocomplete(q)}
