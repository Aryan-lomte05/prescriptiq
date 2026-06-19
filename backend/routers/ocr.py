# routers/ocr.py
"""
POST /api/ocr

Accepts a base64-encoded prescription image, preprocesses it with OpenCV,
and routes it to the appropriate Groq vision model for structured extraction.

CRITICAL (Requirements.md FR-01f, CLAUDE.md §Constraint 4):
  The prescription image is NEVER retained server-side.
  It is decoded, preprocessed in memory, sent to Groq, and immediately discarded.
  No file is written to disk. The response contains only structured text data.

Image preprocessing pipeline (FR-01g, Aryan-Tasks §Task 6):
  1. CLAHE contrast enhancement (improves faded ink)
  2. Otsu binarization (noise removal, improves OCR accuracy)
  3. Deskew via Hough line transform (corrects scan tilt)

Model routing:
  handwritten/mixed → llama-4-maverick (higher capacity, 128k context)
  printed/unknown   → llama-4-scout (faster, excellent for clean text)
"""
import asyncio
import logging
from fastapi import APIRouter, HTTPException

from schemas import OCRRequest, OCRResponse, ExtractedMedicine, DiagnosticTest, DualOCRResponse, ConsensedMedicine
from lib.groq_client import call_ocr, call_ocr_focused
from lib.qwen_client import call_ocr_qwen
from lib.consensus import build_consensus
from lib.ocr_utils import preprocess_image_base64 as _preprocess_image_base64, confidence_reason_from_medicine

logger = logging.getLogger("prescriptiq.ocr")
router = APIRouter(prefix="/ocr", tags=["ocr"])


# Preprocessing logic lives in lib/ocr_utils.py (shared with WhatsApp webhook)


# ---------------------------------------------------------------------------
# OCR endpoint
# ---------------------------------------------------------------------------

@router.post("", response_model=OCRResponse)
async def ocr_prescription(request: OCRRequest):
    """
    POST /api/ocr

    Extracts structured medicine data from a prescription image.
    Image is processed in memory only — never written to disk.

    Confidence classification (per Requirements.md FR-01d):
      high   → clearly readable brand name
      medium → partially readable (requires user confirmation)
      low    → barely readable (requires user correction or manual entry)

    Error cases:
      - prescription_not_detected: Image doesn't appear to be a prescription
      - all_illegible: No medicine names could be extracted
    """
    if not request.image_base64:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    # Preprocess image (in memory only — image never persisted)
    processed_b64 = _preprocess_image_base64(request.image_base64)

    # Call Groq vision
    result = await call_ocr(processed_b64, request.prescription_type)

    # Check for Groq error
    if result.get("error"):
        code = result.get("code", "OCR_FAILED")
        if code == "OCR_FAILED":
            raise HTTPException(
                status_code=503,
                detail={
                    "error": True,
                    "code": "OCR_FAILED",
                    "message": result.get("message", "Prescription scan failed"),
                    "recoverable": True,
                    "fallback_action": "manual_entry"
                }
            )

    # Parse extracted medicines
    raw_medicines = result.get("medicines", [])
    if not raw_medicines:
        raise HTTPException(
            status_code=422,
            detail={
                "error": True,
                "code": "prescription_not_detected",
                "message": "No medicines found in this image. Please try manual entry.",
                "recoverable": True,
                "fallback_action": "manual_entry"
            }
        )

    # Check if all illegible (FR-01 error case)
    all_illegible = all(m.get("illegible", False) for m in raw_medicines)
    if all_illegible:
        raise HTTPException(
            status_code=422,
            detail={
                "error": True,
                "code": "all_illegible",
                "message": "The prescription handwriting could not be read. Please use manual entry.",
                "recoverable": True,
                "fallback_action": "manual_entry"
            }
        )

    # Build response
    medicines = []
    for m in raw_medicines:
        medicines.append(ExtractedMedicine(
            name=m.get("name", ""),
            strength=m.get("strength"),
            form=m.get("form"),
            frequency=m.get("frequency"),
            duration=m.get("duration"),
            confidence=m.get("confidence", "low"),
            confidence_reason=confidence_reason_from_medicine(m),
            illegible=m.get("illegible", False),
            raw_text=m.get("raw_text")
        ))

    diagnostic_tests = []
    for t in result.get("diagnostic_tests", []):
        diagnostic_tests.append(DiagnosticTest(
            name=t.get("name", ""),
            confidence=t.get("confidence", "medium")
        ))

    # Compute overall confidence
    confidence_rank = {"high": 3, "medium": 2, "low": 1}
    legible_meds = [m for m in medicines if not m.illegible]
    if legible_meds:
        avg = sum(confidence_rank.get(m.confidence, 1) for m in legible_meds) / len(legible_meds)
        overall_confidence = "high" if avg >= 2.5 else "medium" if avg >= 1.5 else "low"
    else:
        overall_confidence = "low"

    model_used = result.get("_model_used", "meta-llama/llama-4-scout-17b-16e-instruct")

    logger.info(
        f"[OCR] Done: {len(medicines)} medicines, overall_confidence={overall_confidence}"
    )

    return OCRResponse(
        medicines=medicines,
        prescription_type_detected=result.get("prescription_type", request.prescription_type),
        overall_confidence=overall_confidence,
        diagnostic_tests=diagnostic_tests,
        model_used=model_used
    )


# ---------------------------------------------------------------------------
# Dual-OCR endpoint  — POST /api/ocr/dual
# ---------------------------------------------------------------------------

@router.post("/dual", response_model=DualOCRResponse)
async def ocr_dual(request: OCRRequest):
    """
    POST /api/ocr/dual

    Runs BOTH Groq Llama-4-Scout AND Qwen2.5-VL-72B simultaneously on the
    same preprocessed image, then pipes both outputs through the consensus
    engine to produce a merged, field-level verified result.

    Resolution states per medicine:
      consensus_verified  — both models resolved to same DB entry
      consensus_bridged   — neither alone passed resolver, but both point
                            to same DB entry in relaxed candidate lists
                            (solves the Andial/ANDML/Andil case)
      model_a_only        — only Groq found a safe match
      model_b_only        — only Qwen found a safe match
      disagreement        — both found matches, different entries
      unresolved          — no model found a safe match
    """
    if not request.image_base64:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    processed_b64 = _preprocess_image_base64(request.image_base64)

    # Run both models in parallel
    groq_result, qwen_result = await asyncio.gather(
        call_ocr(processed_b64, request.prescription_type),
        call_ocr_qwen(processed_b64, request.prescription_type),
        return_exceptions=True
    )

    if isinstance(groq_result, Exception):
        logger.error(f"[OCR/dual] Groq exception: {groq_result}")
        groq_result = {"error": True, "medicines": [], "code": "GROQ_EXCEPTION"}
    if isinstance(qwen_result, Exception):
        logger.error(f"[OCR/dual] Qwen exception: {qwen_result}")
        qwen_result = {"error": True, "medicines": [], "code": "QWEN_EXCEPTION"}

    groq_meds = groq_result.get("medicines", []) if not groq_result.get("error") else []
    qwen_meds  = qwen_result.get("medicines", []) if not qwen_result.get("error") else []

    if not groq_meds and not qwen_meds:
        raise HTTPException(
            status_code=503,
            detail={
                "error": True,
                "code": "DUAL_OCR_FAILED",
                "message": "Both OCR models failed or found no medicines.",
                "groq_error": groq_result.get("code"),
                "qwen_error": qwen_result.get("code"),
                "recoverable": True,
                "fallback_action": "manual_entry"
            }
        )

    consensus_list = build_consensus(groq_meds, qwen_meds)

    consensed = []
    for item in consensus_list:
        ja = item.get("jan_aushadhi")
        ja_name  = (ja.get("salt_normalized") or ja.get("salt_name", "")) if ja else None
        ja_price = float(ja.get("price") or ja.get("mrp") or 0) if ja else None

        consensed.append(ConsensedMedicine(
            name=item["name"],
            raw_groq=item.get("raw_groq"),
            raw_qwen=item.get("raw_qwen"),
            resolution_state=item["resolution_state"],
            consensus_score=item.get("consensus_score", 0.0),
            composition=item.get("composition_str") or None,
            price_inr=item.get("price_inr"),
            jan_aushadhi_name=ja_name,
            jan_aushadhi_price=ja_price,
            form=item.get("form"),
            strength=item.get("strength"),
            frequency=item.get("frequency"),
            disagreement_note=item.get("disagreement_note"),
        ))

    logger.info(
        f"[OCR/dual] Done: {len(consensed)} medicines | "
        f"verified={sum(1 for c in consensed if 'consensus' in c.resolution_state)} "
        f"unresolved={sum(1 for c in consensed if c.resolution_state == 'unresolved')}"
    )

    return DualOCRResponse(
        medicines=consensed,
        prescription_type_detected=(
            groq_result.get("prescription_type")
            or qwen_result.get("prescription_type")
            or request.prescription_type
        ),
        groq_model=groq_result.get("_model_used", "llama-4-scout"),
        qwen_model=qwen_result.get("_model_used", "qwen2.5-vl-72b"),
        groq_count=len(groq_meds),
        qwen_count=len(qwen_meds),
    )
