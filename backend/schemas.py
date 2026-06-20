# schemas.py
"""
Single source of truth for all PrescriptIQ API request/response models.
Shared between all routers. Frontend team (Divyanshi + Atharva) binds
their TypeScript interfaces to these shapes.

Every field that surfaces to the user carries a source citation —
this is a non-negotiable product requirement (CLAUDE.md §Core Legal Constraints).
"""
from __future__ import annotations
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, ConfigDict


# ---------------------------------------------------------------------------
# Shared primitives
# ---------------------------------------------------------------------------

class CompositionEntry(BaseModel):
    salt: str = Field(..., description="Normalized salt/INN name")
    strength: str = Field(..., description="e.g. '500mg', '125mg'")


class DataSource(BaseModel):
    source: str
    version: str
    url: Optional[str] = None
    last_updated: Optional[str] = None


# ---------------------------------------------------------------------------
# OCR  (/api/ocr)
# ---------------------------------------------------------------------------

class OCRRequest(BaseModel):
    image_base64: str = Field(..., description="Base64-encoded prescription image (JPEG/PNG)")
    prescription_type: str = Field(
        default="unknown",
        description="printed | handwritten | mixed | unknown"
    )


class ExtractedMedicine(BaseModel):
    name: str
    display_name: Optional[str] = None
    strength: Optional[str] = None
    strength_value: Optional[str] = None
    strength_unit: Optional[str] = None
    form: Optional[str] = Field("unknown", description="tablet|capsule|syrup|injection|drops|cream")
    frequency: Optional[str] = Field(None, description="e.g. 1-0-1, OD, BD, TDS")
    duration: Optional[str] = Field(None, description="e.g. '5 days'")
    confidence: str = Field(..., description="high|medium|low")
    confidence_reason: Optional[str] = Field(
        None,
        description="Why this confidence level — specific observation about legibility. e.g. 'brand name partially obscured, strength clearly printed'"
    )
    illegible: bool = False
    raw_text: Optional[str] = Field(None, description="Original text if illegible")


class DiagnosticTest(BaseModel):
    name: str
    confidence: str = Field(..., description="high|medium|low")


class DiagnosticTestResult(BaseModel):
    """CGHS rate lookup result for a single diagnostic test."""
    input_name: str
    found: bool
    code: Optional[str] = Field(None, description="CGHS test code e.g. DX014")
    canonical_name: Optional[str] = Field(None, description="Official CGHS test name")
    cghs_ceiling_rate: Optional[float] = Field(
        None,
        description="Government CGHS ceiling rate in INR. Labs cannot bill CGHS beneficiaries above this."
    )
    unit: Optional[str] = Field(None, description="'per test' | 'per panel' | 'per scan'")
    category: Optional[str] = Field(None, description="Haematology | Biochemistry | Radiology etc.")
    match_score: float = Field(default=0.0, ge=0.0, le=1.0)
    source: str = Field(default="CGHS Rate List 2023-24")
    source_url: Optional[str] = None
    not_found_reason: Optional[str] = None


class OCRResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    medicines: List[ExtractedMedicine]
    prescription_type_detected: str
    overall_confidence: str
    diagnostic_tests: List[DiagnosticTest] = []
    model_used: str = Field(..., description="Groq model that processed this image")


class ConsensedMedicine(BaseModel):
    """
    A single medicine entry produced by the dual-model consensus engine.
    resolution_state drives the UI display:
      consensus_verified  -> green (both models agree, DB entry confirmed)
      consensus_bridged   -> green with asterisk (Andial case — bridged via candidate overlap)
      model_a_only        -> amber (Groq only)
      model_b_only        -> amber (Qwen only)
      disagreement        -> amber with conflict badge
      unresolved          -> red / manual entry required
    """
    model_config = ConfigDict(protected_namespaces=())
    name: str                                   = Field(..., description="Resolved brand name")
    raw_groq: Optional[str]                     = Field(None, description="Raw OCR read from Groq")
    raw_qwen: Optional[str]                     = Field(None, description="Raw OCR read from Qwen")
    resolution_state: str                       = Field(
        ...,
        description="consensus_verified|consensus_bridged|model_a_only|model_b_only|disagreement|unresolved"
    )
    consensus_score: float                      = Field(default=0.0, ge=0.0, le=110.0)
    composition: Optional[str]                  = Field(None, description="Salt composition string")
    price_inr: Optional[float]                  = Field(None, description="Retail price in INR")
    jan_aushadhi_name: Optional[str]            = Field(None, description="JA generic salt name")
    jan_aushadhi_price: Optional[float]         = Field(None, description="JA generic price in INR")
    form: Optional[str]                         = Field(None, description="tablet|syrup|injection|...")
    strength: Optional[str]                     = None
    frequency: Optional[str]                    = None
    disagreement_note: Optional[str]            = Field(
        None,
        description="Set when resolution_state=disagreement: 'Groq: X | Qwen: Y'"
    )


class DualOCRResponse(BaseModel):
    """Response from POST /api/ocr/dual"""
    model_config = ConfigDict(protected_namespaces=())
    medicines: List[ConsensedMedicine]
    prescription_type_detected: str
    groq_model: str
    qwen_model: str
    groq_count: int = Field(..., description="Medicines extracted by Groq")
    qwen_count: int = Field(..., description="Medicines extracted by Qwen")



# ---------------------------------------------------------------------------
# Voice  (/api/voice)
# ---------------------------------------------------------------------------

class VoiceRequest(BaseModel):
    audio_base64: str = Field(..., description="Base64-encoded audio (WAV/MP3/M4A/OGG)")
    language: str = Field(default="auto", description="hi | en | mr | auto")


class VoiceResponse(BaseModel):
    transcript: str = Field(..., description="Verbatim transcript in source language")
    transcript_en: Optional[str] = Field(None, description="English translation if source is non-English")
    symptoms: List[str] = Field(default_factory=list)
    duration_mentioned: Optional[str] = None
    severity_mentioned: Optional[str] = Field(None, description="mild|moderate|severe")
    body_parts_mentioned: List[str] = Field(default_factory=list)
    confidence: str = Field(..., description="high|medium|low")
    language_detected: str


# ---------------------------------------------------------------------------
# Resolve  (/api/resolve)
# ---------------------------------------------------------------------------

class ResolveRequestMedicine(BaseModel):
    name: str
    display_name: Optional[str] = None
    strength: Optional[str] = None
    strength_value: Optional[str] = None
    strength_unit: Optional[str] = None
    form: Optional[str] = "unknown"
    frequency: Optional[str] = None
    duration: Optional[str] = Field(None, description="e.g. '5 days', '1 month'")
    name_for_matching: Optional[str] = Field(None, description="English name used for matching")


class ResolveRequest(BaseModel):
    medicines: List[ResolveRequestMedicine]
    symptoms: List[str] = Field(default_factory=list)
    patient_pincode: Optional[str] = Field(None, description="Used for nearest kendra lookup. Never stored.")
    allergy_profile: List[str] = Field(
        default_factory=list,
        description="Patient-declared sensitivities. Passed per-request, never persisted server-side."
    )
    lat: Optional[float] = Field(None, description="GPS latitude for precise kendra lookup")
    lon: Optional[float] = Field(None, description="GPS longitude for precise kendra lookup")


class BrandMatch(BaseModel):
    match_found: bool
    matched_name: str
    match_score: float = Field(..., ge=0.0, le=1.0)
    confidence: Literal["high", "medium", "low", "none"]
    source: str = Field(default="Indian Medicine Dataset v2.1")
    data_version: str = Field(
        default="Indian Medicine Dataset v2.1",
        description="Dataset version string surfaced on card per FR-03f / NFR-05"
    )


class NPPAResult(BaseModel):
    ceiling_price_per_strip: Optional[float] = None
    ceiling_price_per_unit: Optional[float] = None
    notification: Optional[str] = Field(None, description="e.g. S.O. 1249(E)")
    effective_date: Optional[str] = None
    source: str = Field(default="NPPA IPDMS Schedule-I March 2025")
    found: bool = False


class JanAushadhiResult(BaseModel):
    found: bool
    generic_name: Optional[str] = None
    drug_code: Optional[str] = None
    mrp_per_strip: Optional[float] = None
    units_per_strip: Optional[int] = None
    availability_status: Optional[str] = None
    source: str = Field(default="PMBJP Catalog 2025")
    not_found_reason: Optional[str] = Field(
        None,
        description="Displayed verbatim when found=False. Always 'No public generic listed in PMBJP catalog for this formulation.'"
    )


class TrustBadge(BaseModel):
    who_gmp_certified: bool = Field(..., description="Always true for PMBJP generic medicines")
    cdsco_be_exempt: bool = Field(..., description="True if BE waiver is granted under BCS Class I/III")
    cdsco_be_status: str = Field(..., description="CDSCO BE exemption or bioequivalence status")
    manufacturer_certification_basis: Optional[str] = Field(None, description="Regulatory basis of certification")
    badge_tier: str = Field(..., description="who_gmp_cdsco_approved or who_gmp_certified")
    trust_copy: str = Field(..., description="Patient-facing trust message")
    source: str = Field(..., description="Regulatory citation source")
    version: str = Field(..., description="Data version date/code")


class MarketContext(BaseModel):
    weighted_average_price: float = Field(..., description="Weighted average price of matching brand medicines")
    median_price: float = Field(..., description="Median price of matching brand medicines")
    sample_size: int = Field(..., description="Number of matching brands compared")
    prescribed_price: float = Field(..., description="Prescribed brand's price per strip")
    price_ratio: float = Field(..., description="Ratio of prescribed price to typical price")
    is_outlier: bool = Field(..., description="True if price_ratio >= 3.0")
    outlier_severity: str = Field(..., description="'none' | 'moderate' | 'high'")
    context_copy: str = Field(..., description="Patient-facing explanation copy")
    methodology_note: str = Field(..., description="Listed retail price basis disclosure")
    sample_brands: List[str] = Field(..., description="Sample of brands included in the comparison")


class KendraResult(BaseModel):
    kendra_id: str
    name: str
    address: Optional[str] = None
    pincode: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    distance_km: float


class CostProjectionPeriod(BaseModel):
    branded: float
    generic: float
    saving: float


class CostProjection(BaseModel):
    projection_available: bool = True
    reason: Optional[str] = None
    message: Optional[str] = None
    course: Optional[CostProjectionPeriod] = None
    monthly: Optional[CostProjectionPeriod] = None
    three_months: Optional[CostProjectionPeriod] = None
    six_months: Optional[CostProjectionPeriod] = None
    real_world_equivalent: Optional[str] = Field(
        None,
        description="Humanized saving comparison, e.g. '≈ one LPG cylinder refill'"
    )
    duration_days: Optional[int] = None


class SymptomFrequency(BaseModel):
    frequency_percent: int = Field(..., ge=0, le=100)
    symptom_cluster: str
    context_note: str = Field(
        ...,
        description="Hardcoded grounding note — never LLM-generated. Required by CLAUDE.md §Legal Constraints."
    )
    resolution_action: str = Field(
        ...,
        description="Calm non-confrontational resolution. Hardcoded. Never alarming."
    )
    source: str = Field(default="BODHI Ontology v2.1 / NHP India")


class AllergyAlert(BaseModel):
    composition: str
    declared_sensitivity: str
    alert_text: str = Field(
        ...,
        description="Follows exact copy: 'Contains [composition] which overlaps with your declared profile for [sensitivity]'"
    )
    resolution: str = Field(
        default="Mention this to your pharmacist or at your next consultation.",
        description="Never uses: 'unsafe', 'contraindicated', 'do not take'"
    )


class ScheduleResult(BaseModel):
    times_per_day: int
    morning: bool
    afternoon: bool
    evening: bool
    bedtime: bool = False
    as_needed: bool = False
    duration_days: int
    food_instruction: Optional[str] = None


class ResolvedMedicine(BaseModel):
    input_name: str
    brand_match_found: bool = False
    brand_match: Optional[BrandMatch] = None
    branded_price_per_strip: Optional[float] = Field(
        None,
        description="Branded drug's actual retail price per strip (from Indian Medicine Dataset). "
                    "Used by frontend to compute price delta vs NPPA ceiling (FR-05c)."
    )
    composition: List[CompositionEntry] = Field(default_factory=list)
    nppa: NPPAResult
    jan_aushadhi: JanAushadhiResult
    trust_badge: Optional[TrustBadge] = None
    market_context: Optional[MarketContext] = None
    nearest_kendra: Optional[KendraResult] = None
    cost_projection: Optional[CostProjection] = None
    symptom_frequency: Optional[SymptomFrequency] = Field(
        None,
        description="Omitted entirely when no BODHI match. Never shown as 0%."
    )
    allergy_alerts: List[AllergyAlert] = Field(default_factory=list)
    schedule: Optional[ScheduleResult] = None
    match_audit: Optional[dict] = Field(
        None,
        description=(
            "Full match audit trail — method, score, strength_verified, suffix_safe, flag. "
            "Surfaced to judge/reviewer to prove no silent false positives. "
            "match_method: exact_brand | fuzzy_brand_with_strength | salt_direct | unmatched"
        )
    )


class DrugInteraction(BaseModel):
    salt_a: str = Field(..., description="First interacting salt name")
    salt_b: str = Field(..., description="Second interacting salt name")
    severity: str = Field(..., description="minor | moderate | major")
    description: str = Field(..., description="Patient-friendly non-alarmist warning text")
    source: str = Field(..., description="Interaction data source citation")
    data_tier: str = Field(..., description="live_rxnorm | offline_fallback")


class InteractionCheckResult(BaseModel):
    checked_pairs: int = Field(..., description="Number of drug pairs analyzed")
    interactions_found: List[DrugInteraction] = Field(default_factory=list, description="Found interactions list")
    unresolved_salts: List[str] = Field(default_factory=list, description="List of salts that could not be checked")
    data_tier: str = Field(..., description="live_rxnorm | offline_fallback | mixed")
    methodology_note: str = Field(..., description="Patient-facing methodology disclosure note")


class ResolveResponse(BaseModel):
    results: List[ResolvedMedicine]
    interaction_check: Optional[InteractionCheckResult] = None
    data_disclaimer: str = Field(
        default=(
            "This information is derived from publicly available government data sources. "
            "It does not constitute medical advice or a recommendation to substitute any prescribed medicine."
        )
    )
    data_sources: List[DataSource] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Card  (/api/card)
# ---------------------------------------------------------------------------

class CardRequest(BaseModel):
    prescription_id: Optional[str] = None
    resolved_medicines: List[ResolvedMedicine]
    symptoms: List[str] = Field(default_factory=list)
    patient_name: Optional[str] = None
    date: Optional[str] = None
    patient_pincode: Optional[str] = None


class CardResponse(BaseModel):
    prescription_id: str
    pdf_base64: Optional[str] = None
    message: str = "Card generated successfully"


# ---------------------------------------------------------------------------
# Merkle  (/api/merkle)
# ---------------------------------------------------------------------------

class MerkleAnchor(BaseModel):
    dataset_name: str
    root_hash: str
    entry_count: int
    computed_at: str
    source_version: str
    sample_proof: List[str] = Field(
        default_factory=list,
        description="Merkle proof path for the first entry — shows judges how verification works"
    )


# ---------------------------------------------------------------------------
# Diagnostics  (/api/diagnostics)
# ---------------------------------------------------------------------------

class DiagnosticsRequest(BaseModel):
    tests: List[str] = Field(
        ...,
        description="List of diagnostic test names to look up (from OCR or manual entry)"
    )


class DiagnosticsResponse(BaseModel):
    results: List[DiagnosticTestResult]
    total_cghs_cost: Optional[float] = Field(
        None,
        description="Sum of all found CGHS ceiling rates — total govt-benchmarked cost for the panel"
    )
    data_disclaimer: str = Field(
        default=(
            "CGHS rates are government ceiling rates for CGHS-empanelled diagnostic labs. "
            "Private labs may charge more. These rates apply to CGHS beneficiaries. "
            "Source: Ministry of Health and Family Welfare, Govt. of India."
        )
    )
    data_source: str = Field(default="CGHS Rate List 2023-24")
    data_source_url: str = Field(default="https://cghs.gov.in")


# ---------------------------------------------------------------------------
# Interactions Standalone Request
# ---------------------------------------------------------------------------

class InteractionsCheckRequest(BaseModel):
    salts: List[str] = Field(..., description="List of normalized salt names to check for interactions")


# ---------------------------------------------------------------------------
# ICMR-NIN Dietary & Lifestyle Co-Prescriptions  (/api/icmr/guidelines)
# ---------------------------------------------------------------------------

class IcmrDiet(BaseModel):
    recommended: List[str] = Field(..., description="List of foods/dietary habits recommended for this drug class")
    avoid: List[str] = Field(..., description="List of foods/dietary habits to avoid with this drug class")
    meal_timing: str = Field(..., description="Medicine and meal timing guidance specific to this drug class")


class IcmrLifestyle(BaseModel):
    exercise: str = Field(..., description="Exercise recommendations from ICMR-NIN 2024")
    sleep: str = Field(..., description="Sleep guidance from ICMR-NIN 2024")
    stress: str = Field(..., description="Stress management guidance from ICMR-NIN 2024")


class IcmrGuideline(BaseModel):
    drug_class: str = Field(..., description="Therapeutic drug class name e.g. 'Anti-Diabetic'")
    title: str = Field(..., description="Patient-friendly guideline card title")
    summary: str = Field(..., description="2–3 sentence summary of why diet/lifestyle matters for this class")
    diet: IcmrDiet
    lifestyle: IcmrLifestyle
    icmr_reference: str = Field(..., description="Specific ICMR-NIN 2024 chapter reference")
    source: str = Field(default="National Institute of Nutrition (ICMR), Hyderabad")
    source_url: str = Field(default="https://www.nin.res.in/downloads/DietaryGuidelinesforIndians2024.pdf")
    matched_medicine: str = Field(..., description="The input medicine name that triggered this guideline")


class IcmrRequest(BaseModel):
    medicines: List[str] = Field(
        ...,
        description="List of resolved active ingredient or medicine names to match against ICMR-NIN guidelines"
    )


class IcmrResponse(BaseModel):
    guidelines: List[IcmrGuideline] = Field(
        default_factory=list,
        description="Matched ICMR-NIN dietary/lifestyle guideline cards (one per therapeutic class, deduplicated)"
    )
    disclaimer: str = Field(
        default=(
            "These dietary and lifestyle suggestions are general guidance based on ICMR-NIN 2024 recommendations "
            "for the indicated therapeutic class. They do not constitute medical advice and must not replace "
            "instructions from your treating physician or pharmacist."
        )
    )
    source: str = Field(default="ICMR-NIN Dietary Guidelines for Indians 2024")
    source_url: str = Field(default="https://www.nin.res.in/downloads/DietaryGuidelinesforIndians2024.pdf")

