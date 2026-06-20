# lib/easyocr_client.py
"""
Tier 1 OCR: EasyOCR (local, free, zero API cost).

Runs on the same machine — no network call. Used as the first pass
before escalating to Groq vision. If confidence is good enough, Groq
is never called.

Pipeline:
  1. Decode base64 image → numpy array
  2. Run EasyOCR (English, no GPU needed)
  3. Return raw text + confidence stats for the cascade to evaluate

The caller decides whether to escalate based on avg_confidence.
Threshold: >= 0.60 avg confidence → try text model path
            < 0.60              → escalate to Groq vision
"""
import base64
import logging
import numpy as np
from io import BytesIO
from typing import Optional

logger = logging.getLogger("prescriptiq.easyocr_client")

# Lazy singleton — model weights load once (~500MB), reused across requests
_reader = None


def _get_reader():
    global _reader
    if _reader is None:
        try:
            import easyocr
            logger.info("[EasyOCR] Loading model (first call — may take 10-20s)...")
            _reader = easyocr.Reader(["en"], gpu=False, verbose=False)
            logger.info("[EasyOCR] Model ready")
        except Exception as e:
            logger.warning(f"[EasyOCR] Could not load model: {e}")
            _reader = None
    return _reader


ESCALATION_THRESHOLD = 0.60   # below this avg confidence → escalate to Groq vision
MIN_TEXT_LENGTH      = 10     # fewer than 10 chars of text → definitely escalate


def extract_text_easyocr(image_base64: str) -> dict:
    """
    Run EasyOCR on a base64-encoded image.

    Returns:
      {
        "available":       bool,   # False if easyocr not installed / model failed
        "full_text":       str,    # concatenated text from all detected regions
        "avg_confidence":  float,  # mean confidence across all regions (0.0–1.0)
        "should_escalate": bool,   # True → caller should use Groq vision instead
        "regions":         list,   # raw EasyOCR output: [[bbox, text, conf], ...]
      }
    """
    reader = _get_reader()
    if reader is None:
        return {
            "available": False,
            "full_text": "",
            "avg_confidence": 0.0,
            "should_escalate": True,
            "regions": [],
        }

    try:
        # Decode base64 → numpy array (EasyOCR accepts numpy arrays directly)
        img_bytes = base64.b64decode(image_base64)
        from PIL import Image
        img = Image.open(BytesIO(img_bytes)).convert("RGB")
        img_np = np.array(img)

        results = reader.readtext(img_np)

        if not results:
            return {
                "available": True,
                "full_text": "",
                "avg_confidence": 0.0,
                "should_escalate": True,
                "regions": [],
            }

        texts = [r[1] for r in results]
        confidences = [r[2] for r in results]
        full_text = "\n".join(texts)
        avg_conf = float(np.mean(confidences)) if confidences else 0.0

        should_escalate = (
            avg_conf < ESCALATION_THRESHOLD or
            len(full_text.strip()) < MIN_TEXT_LENGTH
        )

        logger.info(
            f"[EasyOCR] {len(results)} regions, avg_conf={avg_conf:.2f}, "
            f"text_len={len(full_text)}, escalate={should_escalate}"
        )

        return {
            "available": True,
            "full_text": full_text,
            "avg_confidence": avg_conf,
            "should_escalate": should_escalate,
            "regions": results,
        }

    except Exception as e:
        logger.warning(f"[EasyOCR] Extraction failed: {e}")
        return {
            "available": True,
            "full_text": "",
            "avg_confidence": 0.0,
            "should_escalate": True,
            "regions": [],
        }
