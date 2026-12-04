# routers/ocr.py
"""
POST /api/ocr — prescription photo -> list of medicines as written.

One Groq vision call (free tier). The image is resized in memory, sent once,
and discarded. Nothing is written to disk or logged.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException

from lib.groq_client import call_ocr
from lib.ocr_utils import BadImage, prepare_image_base64
from lib.ratelimit import limiter
from schemas import DiagnosticTest, ExtractedMedicine, OCRRequest, OCRResponse

logger = logging.getLogger("prescriptiq.ocr")
router = APIRouter(prefix="/ocr", tags=["ocr"])


def _fail(status: int, code: str, message: str):
    raise HTTPException(status_code=status, detail={
        "error": True, "code": code, "message": message,
        "recoverable": True, "fallback_action": "manual_entry"})


@router.post("", response_model=OCRResponse, dependencies=[Depends(limiter("ocr", 30))])
async def ocr_prescription(request: OCRRequest):
    try:
        img = prepare_image_base64(request.image_base64)
    except BadImage as e:
        _fail(400, "BAD_IMAGE", f"{e}. Please take a clear photo of the prescription.")

    result = await call_ocr(img)
    del img
    if result.get("error"):
        _fail(503, result["code"], result["message"])
    if not result["is_prescription"]:
        _fail(422, "prescription_not_detected",
              "This doesn't look like a prescription. Try again with the whole page in view, or type the medicines.")
    meds = result["medicines"]
    if not meds:
        _fail(422, "prescription_not_detected", "No medicines found in this photo. You can type them instead.")
    if all(m["illegible"] for m in meds):
        _fail(422, "all_illegible", "The handwriting could not be read. You can type the medicines instead.")

    rank = {"high": 3, "medium": 2, "low": 1}
    legible = [m for m in meds if not m["illegible"]]
    avg = sum(rank[m["confidence"]] for m in legible) / len(legible)
    logger.info(f"[OCR] {len(meds)} medicines, {len(result['diagnostic_tests'])} tests")
    return OCRResponse(
        medicines=[ExtractedMedicine(**m) for m in meds],
        prescription_type_detected=result["prescription_type"],
        overall_confidence="high" if avg >= 2.5 else "medium" if avg >= 1.5 else "low",
        diagnostic_tests=[DiagnosticTest(**t) for t in result["diagnostic_tests"]],
        model_used=result["model"],
    )
