# lib/groq_client.py
"""
All Groq calls (free tier): prescription OCR, voice transcription, and
transcript -> structured medicines / symptoms.

Principles
  * One vision call per scan. No second model, no paid fallback.
  * The model TRANSCRIBES; it does not guess drug names. Matching and the
    patient's confirmation happen in lib/drugdb.py, against real data.
  * JSON mode for every structured call; schema enforced in the prompt and
    re-validated in code.
  * Async client + async back-off, so a slow call never blocks other users.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os

from groq import AsyncGroq

logger = logging.getLogger("prescriptiq.groq")

VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")

_client: AsyncGroq | None = None


def _get_client() -> AsyncGroq:
    global _client
    if _client is None:
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set")
        _client = AsyncGroq(api_key=key, max_retries=0, timeout=45)
    return _client


def _error(code: str, message: str) -> dict:
    return {"error": True, "code": code, "message": message, "recoverable": True,
            "fallback_action": "manual_entry"}


async def _chat_json(messages: list, model: str, max_tokens: int) -> dict:
    """JSON-mode chat with back-off on rate limits (free tier) and one parse retry."""
    delay = 2.0
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = await _get_client().chat.completions.create(
                model=model, messages=messages, temperature=0.0, max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content or "{}")
        except json.JSONDecodeError as e:
            last_exc = e
        except Exception as e:  # groq.RateLimitError, APIStatusError, timeouts
            last_exc = e
            status = getattr(e, "status_code", None)
            if status not in (429, 500, 502, 503, 504) and "rate" not in str(e).lower():
                break
            logger.warning(f"[Groq] transient error (attempt {attempt + 1}): {status}")
        await asyncio.sleep(delay)
        delay *= 2
    raise RuntimeError(f"Groq call failed: {last_exc}")


# ---------------------------------------------------------------------------
# Prescription image -> medicines
# ---------------------------------------------------------------------------
OCR_PROMPT = """You read photos of Indian medical prescriptions and copy out what is written.
Return JSON exactly in this shape:
{
  "is_prescription": true,
  "medicines": [
    {
      "name": "medicine name exactly as written, e.g. 'Tab Augmentin 625' -> 'Augmentin 625'",
      "strength": "e.g. '500mg' or null",
      "form": "tablet|capsule|syrup|suspension|injection|drops|cream|gel|ointment|inhaler|sachet|null",
      "frequency": "as written, e.g. '1-0-1', 'BD', 'TDS', 'OD', 'SOS', or null",
      "duration": "e.g. '5 days', '1 month', or null",
      "confidence": "high|medium|low",
      "illegible": false,
      "raw_text": "the characters you can see for this line"
    }
  ],
  "diagnostic_tests": [{"name": "string", "confidence": "high|medium|low"}],
  "prescription_type": "printed|handwritten|mixed"
}
Rules:
- Copy, do not correct. If letters are unclear, write what you see and lower the confidence.
  Never replace an unclear word with a different medicine you think it might be.
- If a medicine line cannot be read at all, set "illegible": true and put the visible characters in "raw_text".
- Skip patient name, doctor name, clinic address, dates, signatures and diagnoses.
- Do not add any advice, diagnosis or explanation.
- If the image is not a prescription or medicine label, return {"is_prescription": false, "medicines": [], "diagnostic_tests": [], "prescription_type": "printed"}."""

_CONF = {"high", "medium", "low"}


def _clean_medicine(m: dict) -> dict | None:
    if not isinstance(m, dict):
        return None
    name = str(m.get("name") or "").strip()
    raw = str(m.get("raw_text") or "").strip() or None
    illegible = bool(m.get("illegible")) or not name
    if illegible and not raw and not name:
        return None
    conf = m.get("confidence") if m.get("confidence") in _CONF else "low"
    return {
        "name": name or raw or "",
        "strength": (str(m["strength"]).strip() or None) if m.get("strength") else None,
        "form": (str(m["form"]).strip().lower() or None) if m.get("form") else None,
        "frequency": (str(m["frequency"]).strip() or None) if m.get("frequency") else None,
        "duration": (str(m["duration"]).strip() or None) if m.get("duration") else None,
        "confidence": "low" if illegible else conf,
        "illegible": illegible,
        "raw_text": raw,
    }


async def call_ocr(image_base64: str, mime: str = "image/jpeg") -> dict:
    """One vision call. Returns {medicines, diagnostic_tests, prescription_type, is_prescription, model}."""
    messages = [
        {"role": "system", "content": OCR_PROMPT},
        {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_base64}"}},
            {"type": "text", "text": "Copy out the medicines and tests on this prescription."},
        ]},
    ]
    try:
        data = await _chat_json(messages, VISION_MODEL, 2048)
    except Exception as e:
        logger.warning(f"[OCR] failed: {e}")
        return _error("OCR_FAILED", "We couldn't read the photo right now. You can type the medicines instead.")
    meds = [c for c in (_clean_medicine(m) for m in data.get("medicines") or []) if c]
    tests = [{"name": str(t.get("name")).strip(),
              "confidence": t.get("confidence") if t.get("confidence") in _CONF else "medium"}
             for t in data.get("diagnostic_tests") or [] if isinstance(t, dict) and t.get("name")]
    return {
        "is_prescription": data.get("is_prescription", True) is not False,
        "medicines": meds,
        "diagnostic_tests": tests,
        "prescription_type": data.get("prescription_type") if data.get("prescription_type") in
        ("printed", "handwritten", "mixed") else "printed",
        "model": VISION_MODEL,
    }


# ---------------------------------------------------------------------------
# Voice
# ---------------------------------------------------------------------------
async def transcribe_audio(audio_base64: str, language: str = "auto", filename: str = "audio.webm") -> dict:
    try:
        audio = io.BytesIO(base64.b64decode(audio_base64))
        audio.name = filename
        kwargs = {"file": audio, "model": WHISPER_MODEL, "response_format": "verbose_json"}
        if language and language != "auto":
            kwargs["language"] = language
        resp = await _get_client().audio.transcriptions.create(**kwargs)
        return {"transcript": (resp.text or "").strip(),
                "language_detected": getattr(resp, "language", None) or language}
    except Exception as e:
        logger.warning(f"[Voice] transcription failed: {e}")
        return _error("TRANSCRIPTION_FAILED", "We couldn't hear that clearly. Please try again or type it.")


VOICE_RX_PROMPT = """A patient is reading their prescription aloud (the text may be Hindi, English or mixed, possibly transliterated).
Return JSON: {"medicines": [{"name": "medicine name in English letters as spoken", "strength": "e.g. 500mg or null",
"form": "tablet|capsule|syrup|injection|drops|cream|null", "frequency": "e.g. 1-0-1, BD, TDS or null",
"duration": "e.g. 5 days or null", "confidence": "high|medium|low", "illegible": false, "raw_text": "the words heard"}],
"diagnostic_tests": []}
Rules: include only medicines the patient actually said; never add others; no advice."""

SYMPTOM_PROMPT = """Extract only the symptoms the person describes in their own words (any language).
Return JSON: {"symptoms": ["short English phrases"], "duration_mentioned": "string or null",
"severity_mentioned": "mild|moderate|severe or null", "body_parts_mentioned": ["string"],
"transcript_en": "English translation of the whole text"}
Rules: no diagnoses, no medicine names, no advice."""


async def extract_prescription_from_transcript(transcript: str) -> dict:
    try:
        data = await _chat_json([{"role": "system", "content": VOICE_RX_PROMPT},
                                 {"role": "user", "content": transcript}], TEXT_MODEL, 1024)
    except Exception as e:
        logger.warning(f"[Voice/Rx] failed: {e}")
        return _error("VOICE_PRESCRIBE_FAILED", "We couldn't understand the medicines. Please type them.")
    meds = [c for c in (_clean_medicine(m) for m in data.get("medicines") or []) if c]
    return {"medicines": meds, "diagnostic_tests": [], "prescription_type": "voice", "model": TEXT_MODEL}


async def extract_symptoms(text: str) -> dict:
    empty = {"symptoms": [], "duration_mentioned": None, "severity_mentioned": None,
             "body_parts_mentioned": [], "transcript_en": None}
    try:
        data = await _chat_json([{"role": "system", "content": SYMPTOM_PROMPT},
                                 {"role": "user", "content": text}], TEXT_MODEL, 600)
    except Exception as e:
        logger.warning(f"[Symptoms] failed: {e}")
        return empty
    return {
        "symptoms": [str(s) for s in data.get("symptoms") or [] if s][:15],
        "duration_mentioned": data.get("duration_mentioned"),
        "severity_mentioned": data.get("severity_mentioned") if data.get("severity_mentioned")
        in ("mild", "moderate", "severe") else None,
        "body_parts_mentioned": [str(b) for b in data.get("body_parts_mentioned") or []][:10],
        "transcript_en": data.get("transcript_en"),
    }
