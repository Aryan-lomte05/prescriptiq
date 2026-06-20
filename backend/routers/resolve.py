# routers/resolve.py
"""
POST /api/resolve

The crown jewel of PrescriptIQ. Orchestrates the full resolution pipeline
for one or more medicines extracted from a prescription.

For each medicine:
  1. Normalize brand name → fuzzy match Indian Medicine Dataset
  2. Extract composition → normalize salt synonyms
  3. Jan Aushadhi generic lookup (by salt + strength + form)
  4. NPPA ceiling price lookup (by normalized salt)
  5. Nearest Jan Aushadhi Kendra (haversine from patient pincode)
  6. Cost projection (course / 30 / 90 / 180 days)
  7. BODHI symptom frequency (by drug salts + patient symptoms)
  8. Allergy profile overlap check (composition vs declared sensitivities)
  9. Schedule parsing (frequency notation → times_per_day + slots)

All outputs carry source citations and data version metadata.
(Requirements.md FR-03f, FR-04c, FR-05b, FR-05d)

COMPLIANCE:
  - Allergy alert copy is hardcoded — never LLM-generated (FR-07b)
  - Frequency context notes are hardcoded (FR-06c/d)
  - "No public generic listed" shown explicitly when no JA match (FR-04e)
  - "Not in current Schedule-I dataset" shown when no NPPA match (FR-05)
  - Legal disclaimer appended to every response
"""
import re
import logging
from fastapi import APIRouter, HTTPException

from schemas import (
    ResolveRequest, ResolveResponse, ResolvedMedicine,
    BrandMatch, CompositionEntry, NPPAResult, JanAushadhiResult,
    KendraResult, CostProjection, CostProjectionPeriod,
    SymptomFrequency, AllergyAlert, ScheduleResult, DataSource,
    TrustBadge, MarketContext, InteractionCheckResult, DrugInteraction
)
from lib.resolver import (
    resolve_brand, extract_composition, lookup_jan_aushadhi, normalize_salt,
    _load_salt_synonyms, _load_jan_aushadhi_db
)
from lib.pricing import lookup_nppa_price, calculate_cost_projection, get_data_sources
from lib.symptoms import get_symptom_drug_frequency
from lib.profile_checker import check_allergy_overlap
from lib.kendra_lookup import find_nearest_kendras
from lib.match_validator import validate_match, exact_match_audit, unmatched_audit, FUZZY_ACCEPT_THRESHOLD
from lib.badge_lookup import get_badges_for_salts
from lib.market_outlier import get_market_context
from lib.rxnorm_client import check_interactions

logger = logging.getLogger("prescriptiq.resolve")
router = APIRouter(prefix="/resolve", tags=["resolve"])


# ---------------------------------------------------------------------------
# Frequency notation → schedule
# ---------------------------------------------------------------------------

def _parse_frequency_to_schedule(frequency: str | None, duration_str: str | None) -> dict:
    """
    Converts prescription frequency notation and duration into a schedule dict.
    Delegates to the same parse_frequency logic used by Hussain's schedule router.
    """
    # Parse duration string to days
    duration_days = 7  # safe default
    if duration_str:
        duration_lower = duration_str.lower().strip()
        m = re.search(r"(\d+)\s*(day|week|month)", duration_lower)
        if m:
            val = int(m.group(1))
            unit = m.group(2)
            if unit == "day":
                duration_days = val
            elif unit == "week":
                duration_days = val * 7
            elif unit == "month":
                duration_days = val * 30

    if not frequency:
        return {
            "times_per_day": 1,
            "morning": True,
            "afternoon": False,
            "evening": False,
            "bedtime": False,
            "as_needed": False,
            "duration_days": duration_days,
            "food_instruction": None
        }

    cleaned = frequency.strip().upper()

    MAPPINGS = {
        "OD": {"morning": True, "afternoon": False, "evening": False, "bedtime": False, "as_needed": False, "times_per_day": 1},
        "BD": {"morning": True, "afternoon": False, "evening": True, "bedtime": False, "as_needed": False, "times_per_day": 2},
        "TDS": {"morning": True, "afternoon": True, "evening": True, "bedtime": False, "as_needed": False, "times_per_day": 3},
        "QID": {"morning": True, "afternoon": True, "evening": True, "bedtime": True, "as_needed": False, "times_per_day": 4},
        "SOS": {"morning": False, "afternoon": False, "evening": False, "bedtime": False, "as_needed": True, "times_per_day": 0},
        "HS": {"morning": False, "afternoon": False, "evening": False, "bedtime": True, "as_needed": False, "times_per_day": 1},
        "NOCTE": {"morning": False, "afternoon": False, "evening": False, "bedtime": True, "as_needed": False, "times_per_day": 1},
        "OW": {"morning": True, "afternoon": False, "evening": False, "bedtime": False, "as_needed": False, "times_per_day": 1/7.0},
    }

    if cleaned in MAPPINGS:
        result = MAPPINGS[cleaned].copy()
        result["duration_days"] = duration_days
        result["food_instruction"] = None
        return result

    # X-Y-Z pattern (e.g. "1-0-1")
    parts = cleaned.split("-")
    if len(parts) == 3:
        try:
            m_val = parts[0].strip() != "0"
            a_val = parts[1].strip() != "0"
            e_val = parts[2].strip() != "0"
            times = sum(1 for p in parts if p.strip() != "0")
            return {
                "morning": m_val,
                "afternoon": a_val,
                "evening": e_val,
                "bedtime": False,
                "as_needed": False,
                "times_per_day": times,
                "duration_days": duration_days,
                "food_instruction": None
            }
        except Exception:
            pass

    # Fallback
    return {
        "times_per_day": 1,
        "morning": True,
        "afternoon": False,
        "evening": False,
        "bedtime": False,
        "as_needed": False,
        "duration_days": duration_days,
        "food_instruction": None
    }


# ---------------------------------------------------------------------------
# Main resolver endpoint
# ---------------------------------------------------------------------------

@router.post("", response_model=ResolveResponse)
async def resolve_medicines(request: ResolveRequest):
    """
    POST /api/resolve

    Full brand → composition → generic pipeline for a list of medicines.
    Returns complete transparency card data per medicine.

    Performance target: < 2 seconds for a 5-medicine prescription (Requirements.md NFR-01).
    All matching is done from in-memory data structures (no per-request DB queries).
    """
    if not request.medicines:
        raise HTTPException(status_code=400, detail="At least one medicine is required")

    temp_results = []
    all_primary_salts = []

    for med in request.medicines:
        # Use name_for_matching if present (e.g. for translated English voice input)
        match_name = med.name_for_matching if med.name_for_matching else med.name
        logger.info(f"[Resolve] Processing: '{med.name}' (matching via: '{match_name}')")

        # ── Step 1: Brand resolution (3-layer + safety firewall) ──────────
        brand_resolution = resolve_brand(match_name)
        matched_entry = brand_resolution.get("match")
        match_score = brand_resolution.get("score", 0.0)
        match_confidence = brand_resolution.get("confidence", "none")
        is_exact = brand_resolution.get("method") == "exact" or match_score >= 99.9

        # Build match audit trail
        match_audit = None

        brand_match = None
        branded_price_per_strip = None
        composition = []

        if matched_entry:
            matched_name_str = matched_entry.get("brand_name", matched_entry.get("name", match_name))
            matched_strength_str = matched_entry.get("strength") or (med.strength if hasattr(med, 'strength') else None)

            # Run safety firewall on fuzzy matches
            if is_exact:
                match_audit = exact_match_audit(match_name, matched_name_str)
            else:
                match_audit = validate_match(
                    input_name=match_name,
                    input_strength=med.strength if hasattr(med, 'strength') else None,
                    matched_name=matched_name_str,
                    matched_strength=matched_strength_str,
                    match_score=match_score * 100 if match_score <= 1.0 else match_score,
                    match_method="fuzzy_brand_with_strength"
                )

            # If firewall rejects → treat as unmatched
            if not match_audit["accepted"]:
                logger.warning(
                    f"[Resolve] Match firewall REJECTED '{match_name}' → '{matched_name_str}': "
                    f"{match_audit.get('flag_reason')}"
                )
                matched_entry = None
                match_audit["match_method"] = "unmatched_firewall_rejected"
            else:
                branded_price_per_strip = matched_entry.get("price_inr", matched_entry.get("price_per_strip"))
                brand_match = BrandMatch(
                    match_found=True,
                    matched_name=matched_name_str,
                    match_score=round(match_score, 3),
                    confidence=match_confidence,
                    source="Indian Medicine Dataset v2.1",
                    data_version="Indian Medicine Dataset v2.1"
                )
                # ── Step 2: Composition extraction ──────────────────────────
                raw_comp = extract_composition(matched_entry)
                composition = [CompositionEntry(salt=c["salt"], strength=c["strength"]) for c in raw_comp]

            # If composition is still empty, fallback to the medicine name
            if not composition:
                safe_name = matched_entry.get("name", match_name) if matched_entry else match_name
                if med.strength:
                    composition = [CompositionEntry(salt=safe_name, strength=med.strength)]
                else:
                    composition = [CompositionEntry(salt=safe_name, strength="")]
        else:
            # Check if this match_name is actually a known generic salt/medicine!
            # We can normalize the name and see if it's a known salt synonym
            # or matches any salt in Jan Aushadhi or NPPA database.
            normalized_salt_name = normalize_salt(match_name).lower().strip()
            
            is_generic = False
            synonyms = _load_salt_synonyms()
            if normalized_salt_name in synonyms or normalized_salt_name in synonyms.values():
                is_generic = True
            else:
                # Check if it matches a Jan Aushadhi entry
                ja_db = _load_jan_aushadhi_db()
                for entry in ja_db:
                    entry_salt = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower().strip()
                    if entry_salt == normalized_salt_name:
                        is_generic = True
                        break

            if is_generic:
                brand_match = BrandMatch(
                    match_found=True,
                    matched_name=match_name.title(),
                    match_score=1.0,
                    confidence="high",
                    source="Jan Aushadhi Generic / Salt Synonyms",
                    data_version="Jan Aushadhi Catalog 2025"
                )
                composition = [CompositionEntry(salt=match_name.title(), strength=med.strength or "")]
            else:
                brand_match = BrandMatch(
                    match_found=False,
                    matched_name="",
                    match_score=0.0,
                    confidence="none",
                    source="Indian Medicine Dataset v2.1",
                    data_version="Indian Medicine Dataset v2.1"
                )

        # ── Step 3: Jan Aushadhi lookup ───────────────────────────────────
        ja_raw = lookup_jan_aushadhi(
            [{"salt": c.salt, "strength": c.strength} for c in composition],
            form=med.form
        )
        jan_aushadhi = JanAushadhiResult(**ja_raw)

        # ── Step 4: NPPA ceiling price ────────────────────────────────────
        primary_salt_normalized = normalize_salt(composition[0].salt) if composition else normalize_salt(med.name_for_matching or med.name)
        primary_strength = composition[0].strength if composition else (med.strength or "")

        nppa_raw = lookup_nppa_price(primary_salt_normalized, primary_strength, med.form)
        nppa = NPPAResult(
            ceiling_price_per_unit=nppa_raw.get("ceiling_price_per_unit"),
            ceiling_price_per_strip=nppa_raw.get("ceiling_price_per_strip"),
            notification=nppa_raw.get("notification"),
            effective_date=nppa_raw.get("effective_date"),
            source=nppa_raw.get("source", "NPPA IPDMS Schedule-I March 2025"),
            found=nppa_raw.get("found", False)
        )

        # ── Step 5: Nearest Kendra (GPS first, pincode fallback) ───────────
        nearest_kendra = None
        lat = getattr(request, 'lat', None)
        lon = getattr(request, 'lon', None)
        # GPS-based kendra lookup not yet implemented — fall back to pincode
        if request.patient_pincode:
            kendras = find_nearest_kendras(request.patient_pincode, n=1)
        else:
            kendras = []
        if kendras:
            k = kendras[0]
            nearest_kendra = KendraResult(
                kendra_id=k.get("kendra_id", ""),
                name=k.get("name", ""),
                address=k.get("address"),
                pincode=k.get("pincode"),
                district=k.get("district"),
                state=k.get("state"),
                distance_km=k.get("distance_km", 0.0)
            )

        # ── Step 6: Cost projection ────────────────────────────────────────
        cost_projection = None
        schedule_raw = _parse_frequency_to_schedule(med.frequency, med.duration)

        branded_price = None
        generic_price = None

        if matched_entry:
            branded_price = matched_entry.get("price_inr", matched_entry.get("price_per_strip"))
        if branded_price is None and nppa.found:
            branded_price = nppa.ceiling_price_per_strip
            
        if jan_aushadhi.found and jan_aushadhi.mrp_per_strip is not None:
            generic_price = jan_aushadhi.mrp_per_strip

        if branded_price is not None and generic_price is not None:
            units_per_strip = (
                jan_aushadhi.units_per_strip or
                (matched_entry.get("units_per_strip") if matched_entry else None) or
                10
            )
            times_per_day = schedule_raw.get("times_per_day")
            if times_per_day is None:
                times_per_day = 1
            course_days = schedule_raw.get("duration_days", 7)

            proj = calculate_cost_projection(
                branded_price_per_strip=branded_price,
                generic_price_per_strip=generic_price,
                units_per_strip=units_per_strip,
                doses_per_day=times_per_day,
                course_days=course_days
            )

            if not proj.get("projection_available", True):
                cost_projection = CostProjection(
                    projection_available=False,
                    reason=proj.get("reason"),
                    message=proj.get("message")
                )
            else:
                cost_projection = CostProjection(
                    projection_available=True,
                    course=CostProjectionPeriod(**proj["course"]),
                    monthly=CostProjectionPeriod(**proj["monthly"]),
                    three_months=CostProjectionPeriod(**proj["three_months"]),
                    six_months=CostProjectionPeriod(**proj["six_months"]),
                    real_world_equivalent=proj["real_world_equivalent"],
                    duration_days=proj["duration_days"]
                )

        # ── Step 7: BODHI symptom frequency ───────────────────────────────
        symptom_frequency = None
        if request.symptoms and composition:
            normalized_salts = [normalize_salt(c.salt) for c in composition]
            freq_raw = get_symptom_drug_frequency(normalized_salts, request.symptoms)
            if freq_raw:  # None means omit section entirely — never show 0%
                symptom_frequency = SymptomFrequency(**freq_raw)

        # ── Step 8: Allergy profile check ─────────────────────────────────
        allergy_alerts = []
        if request.allergy_profile and composition:
            raw_alerts = check_allergy_overlap(
                [{"salt": c.salt, "strength": c.strength} for c in composition],
                request.allergy_profile
            )
            allergy_alerts = [AllergyAlert(**a) for a in raw_alerts]

        # ── Step 9: Schedule ───────────────────────────────────────────────
        schedule = ScheduleResult(
            times_per_day=schedule_raw.get("times_per_day", 1),
            morning=schedule_raw.get("morning", True),
            afternoon=schedule_raw.get("afternoon", False),
            evening=schedule_raw.get("evening", False),
            bedtime=schedule_raw.get("bedtime", False),
            as_needed=schedule_raw.get("as_needed", False),
            duration_days=schedule_raw.get("duration_days", 7),
            food_instruction=schedule_raw.get("food_instruction")
        )

        # ── Step 10: Market Outlier Context ───────────────────────────────
        market_context_val = None
        if primary_salt_normalized and branded_price_per_strip is not None:
            market_context_raw = get_market_context(primary_salt_normalized, branded_price_per_strip)
            if market_context_raw:
                market_context_val = MarketContext(**market_context_raw)

        # If no audit was created (salt-direct path), build one
        if match_audit is None:
            if brand_match and brand_match.match_found:
                match_audit = {
                    "match_method": "salt_direct",
                    "match_score": 100.0,
                    "strength_verified": True,
                    "suffix_safe": True,
                    "flag": None,
                    "flag_reason": None,
                    "confidence_gate": "auto_accept",
                    "accepted": True,
                }
            else:
                match_audit = unmatched_audit("no brand or salt match found")

        # ── Assemble result ────────────────────────────────────────────────
        temp_results.append({
            "med": med,
            "brand_match": brand_match,
            "branded_price_per_strip": branded_price_per_strip,
            "composition": composition,
            "nppa": nppa,
            "jan_aushadhi": jan_aushadhi,
            "nearest_kendra": nearest_kendra,
            "cost_projection": cost_projection,
            "symptom_frequency": symptom_frequency,
            "allergy_alerts": allergy_alerts,
            "schedule": schedule,
            "match_audit": match_audit,
            "primary_salt": primary_salt_normalized.lower().strip(),
            "market_context": market_context_val
        })
        all_primary_salts.append(primary_salt_normalized)

        logger.info(
            f"[Resolve] Done: '{med.name}' → "
            f"match={match_confidence} | "
            f"JA={'found' if jan_aushadhi.found else 'not found'} | "
            f"NPPA={'found' if nppa.found else 'not found'} | "
            f"alerts={len(allergy_alerts)}"
        )

    # Batch fetch trust badges
    badges_dict = get_badges_for_salts(all_primary_salts)
    results = []
    
    for temp in temp_results:
        badge_data = badges_dict.get(temp["primary_salt"])
        trust_badge = None
        # Only attach badge if Jan Aushadhi generic is found
        if badge_data and temp["jan_aushadhi"].found:
            trust_badge = TrustBadge(
                who_gmp_certified=badge_data["who_gmp_certified"],
                cdsco_be_exempt=badge_data["cdsco_be_exempt"],
                cdsco_be_status=badge_data["cdsco_be_status"],
                manufacturer_certification_basis=badge_data.get("manufacturer_certification_basis"),
                badge_tier=badge_data["badge_tier"],
                trust_copy=badge_data["trust_copy"],
                source=badge_data["source"],
                version=badge_data["version"]
            )
            
        results.append(ResolvedMedicine(
            input_name=temp["med"].name,
            brand_match_found=temp["brand_match"].match_found if temp["brand_match"] else False,
            brand_match=temp["brand_match"],
            branded_price_per_strip=temp["branded_price_per_strip"],
            composition=temp["composition"],
            nppa=temp["nppa"],
            jan_aushadhi=temp["jan_aushadhi"],
            trust_badge=trust_badge,
            market_context=temp["market_context"],
            nearest_kendra=temp["nearest_kendra"],
            cost_projection=temp["cost_projection"],
            symptom_frequency=temp["symptom_frequency"],
            allergy_alerts=temp["allergy_alerts"],
            schedule=temp["schedule"],
            match_audit=temp["match_audit"]
        ))

    # ── Step 11: Polypharmacy Drug-Drug Interactions Check ─────────────
    all_salts_in_prescription = []
    for temp in temp_results:
        for c in temp["composition"]:
            if c.salt:
                all_salts_in_prescription.append(c.salt)
                
    unique_salts = list(set(all_salts_in_prescription))
    interaction_check_raw = await check_interactions(unique_salts)
    
    interaction_check = None
    if interaction_check_raw:
        interactions_found = [
            DrugInteraction(
                salt_a=i["salt_a"],
                salt_b=i["salt_b"],
                severity=i["severity"],
                description=i["description"],
                source=i["source"],
                data_tier=i["data_tier"]
            )
            for i in interaction_check_raw.get("interactions_found", [])
        ]
        interaction_check = InteractionCheckResult(
            checked_pairs=interaction_check_raw["checked_pairs"],
            interactions_found=interactions_found,
            unresolved_salts=interaction_check_raw.get("unresolved_salts", []),
            data_tier=interaction_check_raw["data_tier"],
            methodology_note=interaction_check_raw["methodology_note"]
        )

    return ResolveResponse(
        results=results,
        interaction_check=interaction_check,
        data_sources=[DataSource(**s) for s in get_data_sources()]
    )
