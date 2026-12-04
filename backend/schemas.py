"""
Request/response models. Every field is produced from real data or is an
explicit "not available" — no placeholder or mock fields.

Patient-facing wording lives in the frontend's translation files; the API
returns codes (match_status, composition_status, ...) instead of sentences.
"""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Confidence = Literal["high", "medium", "low"]


# ---------------------------------------------------------------------------
# OCR  (POST /api/ocr)
# ---------------------------------------------------------------------------
class OCRRequest(BaseModel):
    image_base64: str = Field(..., max_length=17_000_000, description="Base64 JPEG/PNG/WebP photo")


class ExtractedMedicine(BaseModel):
    name: str
    strength: Optional[str] = None
    form: Optional[str] = None
    frequency: Optional[str] = Field(None, description="As written: 1-0-1, BD, TDS, OD, SOS ...")
    duration: Optional[str] = Field(None, description="As written: '5 days', '1 month' ...")
    confidence: Confidence
    illegible: bool = False
    raw_text: Optional[str] = None


class DiagnosticTest(BaseModel):
    name: str
    confidence: Confidence


class OCRResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    medicines: List[ExtractedMedicine]
    diagnostic_tests: List[DiagnosticTest] = Field(default_factory=list)
    prescription_type_detected: str
    overall_confidence: Confidence
    model_used: str


# ---------------------------------------------------------------------------
# Voice  (POST /api/voice/prescribe)
# ---------------------------------------------------------------------------
class VoiceRequest(BaseModel):
    audio_base64: str = Field(..., max_length=14_000_000, description="Base64 audio, max ~10 MB")
    language: str = Field("auto", max_length=8, description="ISO code (hi, en, mr, ta, ...) or auto")
    filename: str = Field("audio.webm", max_length=60, description="Extension tells Whisper the format")


# ---------------------------------------------------------------------------
# Resolve  (POST /api/resolve)
# ---------------------------------------------------------------------------
class ResolveRequestMedicine(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    strength: Optional[str] = Field(None, max_length=40)
    form: Optional[str] = Field(None, max_length=40)
    frequency: Optional[str] = Field(None, max_length=40)
    duration: Optional[str] = Field(None, max_length=40)
    brand_id: Optional[int] = Field(
        None, description="The exact product the patient picked from resolution.alternatives")
    composition_confirmed: bool = Field(
        False, description="Patient confirmed the strip lists only the shown ingredients")


class ResolveRequest(BaseModel):
    medicines: List[ResolveRequestMedicine]
    allergy_profile: List[str] = Field(
        default_factory=list, max_length=30,
        description="Patient-declared sensitivities. Used for this request only, never stored.")


class CompositionEntry(BaseModel):
    salt: str
    strength: str = ""


class Alternative(BaseModel):
    id: int
    name: str
    manufacturer: Optional[str] = None
    composition: str
    mrp: Optional[float] = None
    pack: Optional[str] = None


class Resolution(BaseModel):
    kind: Literal["brand", "generic", "unmatched"]
    confidence: Literal["high", "medium", "low", "none"]
    needs_confirmation: bool
    # why confirmation is needed: picked | typo | several_versions | closest | strength_missing | none
    confirm_reason: str
    # complete | check (source lists 2 ingredients; a 3rd may exist) | truncated (more than listed)
    composition_status: Literal["complete", "check", "truncated"]
    matched_name: Optional[str] = None
    manufacturer: Optional[str] = None
    brand_id: Optional[int] = None
    alternatives: List[Alternative] = Field(default_factory=list)


class JanAushadhiResult(BaseModel):
    # exact | needs_strip_check | different_strength | none | not_checked
    match_status: str = "none"
    name: Optional[str] = None
    code: Optional[str] = None
    mrp: Optional[float] = Field(None, description="MRP for the whole pack")
    pack: Optional[str] = None
    price_pending: bool = False
    price_per_unit: Optional[float] = None
    price_unit: Optional[str] = None
    other_strengths: List[str] = Field(default_factory=list)


class PriceComparison(BaseModel):
    unit: str
    brand_per_unit: float
    generic_per_unit: float
    saving_per_unit: float
    saving_percent: int


class CheaperBrand(BaseModel):
    name: str
    manufacturer: Optional[str] = None
    price_per_unit: float
    mrp: Optional[float] = None
    pack: Optional[str] = None


class SameComposition(BaseModel):
    count: int
    unit: str
    min_per_unit: float
    median_per_unit: float
    max_per_unit: float
    cheapest: List[CheaperBrand]


class CostPeriod(BaseModel):
    branded: float
    generic: float
    saving: float


class CostProjection(BaseModel):
    doses_per_day: int
    monthly: CostPeriod
    course: Optional[CostPeriod] = None
    course_days: Optional[int] = None


class AllergyAlert(BaseModel):
    composition: str
    declared_sensitivity: str


class ResolvedMedicine(BaseModel):
    input_name: str
    resolution: Resolution
    composition: List[CompositionEntry] = Field(default_factory=list)
    form: Optional[str] = None
    brand_mrp: Optional[float] = Field(None, description="Brand MRP for the whole pack")
    brand_pack: Optional[str] = None
    brand_price_per_unit: Optional[float] = None
    price_unit: Optional[str] = None
    jan_aushadhi: JanAushadhiResult
    price_comparison: Optional[PriceComparison] = None
    same_composition: Optional[SameComposition] = None
    cost_projection: Optional[CostProjection] = None
    allergy_alerts: List[AllergyAlert] = Field(default_factory=list)


class DrugInteraction(BaseModel):
    salt_a: str
    salt_b: str
    severity: str
    description: str
    source: str


class InteractionCheck(BaseModel):
    checked_pairs: int
    found: List[DrugInteraction] = Field(default_factory=list)


class DataSource(BaseModel):
    id: Literal["brands", "jan_aushadhi"]
    name: str
    url: str
    count: int
    fetched: Optional[str] = Field(None, description="Date the list was fetched (YYYY-MM-DD)")


class ResolveResponse(BaseModel):
    results: List[ResolvedMedicine]
    interactions: InteractionCheck
    sources: List[DataSource]
