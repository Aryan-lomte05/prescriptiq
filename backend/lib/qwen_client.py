# lib/qwen_client.py
"""
OpenRouter client for Qwen2.5-VL-72B-Instruct.

Interface intentionally mirrors lib/groq_client.call_ocr() so the
dual-OCR endpoint can call both clients in parallel via asyncio.gather()
and get the same response shape from each.

API: OpenRouter (OpenAI-compatible).
Model: qwen/qwen2.5-vl-72b-instruct
Auth: OPENROUTER_API_KEY env var.
"""
import os
import json
import logging
import re
from openai import AsyncOpenAI
from lib.groq_client import enrich_medicine  # normalize fields same as Groq path

logger = logging.getLogger("prescriptiq.qwen_client")

from dotenv import load_dotenv
load_dotenv(override=True)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
QWEN_MODEL = "qwen/qwen2.5-vl-72b-instruct"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        if not OPENROUTER_API_KEY:
            raise RuntimeError(
                "OPENROUTER_API_KEY env var not set. "
                "Add it to your .env file to enable Qwen dual-OCR."
            )
        _client = AsyncOpenAI(
            api_key=OPENROUTER_API_KEY,
            base_url=OPENROUTER_BASE_URL,
        )
    return _client


# ---------------------------------------------------------------------------
# System prompt (same extraction contract as Groq client)
# ---------------------------------------------------------------------------
QWEN_OCR_SYSTEM_PROMPT = """You are a precise medical prescription OCR engine.

Extract ALL medicines from the prescription image. For each medicine, return:
{
  "name": "brand name exactly as written",
  "strength": "dosage strength if visible e.g. 500mg",
  "form": "tablet|capsule|syrup|injection|drops|cream|suspension|unknown",
  "frequency": "dosing schedule e.g. 1-0-1, BD, TDS, OD",
  "duration": "treatment duration if written e.g. 5 days",
  "confidence": "high|medium|low",
  "confidence_reason": "one sentence explaining confidence level",
  "illegible": false
}

If a name is completely unreadable, set illegible: true and raw_text to what you see.
Do NOT hallucinate medicine names. If unsure, set confidence to low.
Return ONLY valid JSON in this exact schema:
{
  "prescription_type": "printed|handwritten|mixed",
  "medicines": [...],
  "diagnostic_tests": []
}"""


# ---------------------------------------------------------------------------
# Main OCR call
# ---------------------------------------------------------------------------
async def call_ocr_qwen(image_base64: str, prescription_type: str = "unknown") -> dict:
    """
    Send a preprocessed prescription image to Qwen2.5-VL-72B via OpenRouter.

    Returns the same dict shape as lib/groq_client.call_ocr():
        {
          "medicines": [...],
          "prescription_type": str,
          "diagnostic_tests": [...],
          "_model_used": str,
          "error": bool (optional)
        }
    """
    if not OPENROUTER_API_KEY:
        logger.error("[QwenClient] OPENROUTER_API_KEY not set")
        return {"error": True, "code": "NO_API_KEY", "message": "Qwen API key not configured", "medicines": []}

    try:
        client = _get_client()

        user_content = [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{image_base64}",  # PNG after preprocessing
                    "detail": "high"
                }
            },
            {
                "type": "text",
                "text": (
                    f"This is a {'handwritten' if prescription_type in ('handwritten','mixed') else 'printed'} "
                    f"medical prescription. Extract all medicines exactly as written.\n"
                    f"Return valid JSON only."
                )
            }
        ]

        response = await client.chat.completions.create(
            model=QWEN_MODEL,
            messages=[
                {"role": "system", "content": QWEN_OCR_SYSTEM_PROMPT},
                {"role": "user", "content": user_content}
            ],
            temperature=0.0,  # No creativity — hallucination prevention
            max_tokens=2048,
        )

        raw = response.choices[0].message.content or ""

        # Strip markdown fences if Qwen wraps in ```json
        raw = re.sub(r"^```(?:json)?\s*", "", raw.strip())
        raw = re.sub(r"\s*```$", "", raw.strip())

        data = json.loads(raw)
        data["_model_used"] = QWEN_MODEL

        # Normalize medicines — same enrichment as Groq path (Bug E fix)
        medicines = data.get("medicines", [])
        data["medicines"] = [enrich_medicine(m) for m in medicines]

        logger.info(
            f"[QwenClient] OK — {len(data.get('medicines', []))} medicines extracted"
        )
        return data

    except json.JSONDecodeError as e:
        logger.error(f"[QwenClient] JSON parse error: {e}")
        return {
            "error": True, "code": "JSON_PARSE_ERROR",
            "message": f"Qwen returned non-JSON: {str(e)[:200]}",
            "medicines": [], "_model_used": QWEN_MODEL
        }
    except Exception as e:
        logger.error(f"[QwenClient] API error: {e}")
        return {
            "error": True, "code": "QWEN_FAILED",
            "message": str(e)[:300],
            "medicines": [], "_model_used": QWEN_MODEL
        }
