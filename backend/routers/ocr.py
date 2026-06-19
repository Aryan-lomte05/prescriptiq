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
import logging
from fastapi import APIRouter, HTTPException

from schemas import OCRRequest, OCRResponse, ExtractedMedicine, DiagnosticTest
from lib.groq_client import call_ocr, call_ocr_focused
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
