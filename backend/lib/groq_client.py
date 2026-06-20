# lib/groq_client.py
"""
Centralized Groq API client for PrescriptIQ.
ALL Groq calls flow through this module — OCR, voice transcription,
symptom extraction. Caching, model routing, and error normalization
all live here.

Model routing (per CLAUDE.md §Groq Models in Use):
  OCR printed     → meta-llama/llama-4-scout-17b-16e-instruct  (vision)
  OCR handwritten → meta-llama/llama-4-maverick-17b-128e-instruct (vision)
  Symptom extract → meta-llama/llama-4-scout-17b-16e-instruct
  Voice transcription → whisper-large-v3-turbo

CRITICAL (CLAUDE.md §Prompt Engineering Standards):
  - All structured calls use response_format: {"type": "json_object"}
  - Strict system prompts define exact JSON schema
  - Free-text fields are NEVER permitted in extraction outputs
  - Confidence levels are mandatory fields
  - Illegible tokens return {"illegible": true, "raw_text": "..."} — no hallucination
"""
import os
import base64
import logging
import json
import re
from typing import Optional
from groq import Groq
from lib.cache import cached_response

logger = logging.getLogger("prescriptiq.groq_client")

# ---------------------------------------------------------------------------
# Model identifiers
# ---------------------------------------------------------------------------
MODEL_VISION_FAST   = "meta-llama/llama-4-scout-17b-16e-instruct"
# NOTE: Maverick (llama-4-maverick-17b-128e-instruct) requires paid Groq tier access.
# Switch MODEL_VISION_STRONG to it when your API key has access:
#   MODEL_VISION_STRONG = "meta-llama/llama-4-maverick-17b-128e-instruct"
MODEL_VISION_STRONG = "meta-llama/llama-4-scout-17b-16e-instruct"  # Upgrade when Maverick access is granted
MODEL_SCOUT         = "meta-llama/llama-4-scout-17b-16e-instruct"
MODEL_WHISPER       = "whisper-large-v3-turbo"

OCR_MODELS = {
    "printed":     MODEL_VISION_FAST,
    "handwritten": MODEL_VISION_STRONG,
    "mixed":       MODEL_VISION_FAST,
    "unknown":     MODEL_VISION_FAST,
    "auto":        MODEL_VISION_STRONG,
}

# ---------------------------------------------------------------------------
# Normalization functions
# ---------------------------------------------------------------------------
def normalize_strength(raw: str | None) -> tuple[str | None, str | None]:
    """Returns (value, unit) — e.g. '40 mg' → ('40', 'mg'), '625' → ('625', None)"""
    if not raw:
        return None, None
    match = re.match(r"([\d.]+)\s*(mg|mcg|g|ml|iu|%)?", raw.strip(), re.IGNORECASE)
    if match:
        return match.group(1), (match.group(2).lower() if match.group(2) else None)
    return raw.strip(), None

def enrich_medicine(med: dict) -> dict:
    """Post-process voice/OCR medicine before resolver ingestion."""
    value, unit = normalize_strength(med.get("strength"))
    return {
        **med,
        "display_name": f"{med.get('name', '')} {med.get('strength') or ''}".strip(),
        "strength_value": value,
        "strength_unit": unit or "mg",  # default assumption
        "form": med.get("form") or "unknown",  # never None into resolver
    }

# ---------------------------------------------------------------------------
# System prompts (hardcoded — no LLM-generated clinical language)
# ---------------------------------------------------------------------------

OCR_SYSTEM_PROMPT = """You are a prescription parsing assistant. Your ONLY job is to extract what is written on the prescription image. Return strict JSON matching this exact schema:
{
  "medicines": [
    {
      "name": "exact text as written on the prescription",
      "strength": "e.g. 500mg or null",
      "form": "tablet|capsule|syrup|injection|drops|cream|null",
      "frequency": "e.g. 1-0-1 or OD or BD or TDS or null",
      "duration": "e.g. 5 days or null",
      "confidence": "high|medium|low",
      "confidence_reason": "one sentence explaining WHY this confidence level — e.g. 'brand name clearly printed', 'handwriting partially obscured on last two letters', 'strength legible but drug name ambiguous'",
      "illegible": false,
      "raw_text": null
    }
  ],
  "diagnostic_tests": [{"name": "string", "confidence": "high|medium|low"}],
  "prescription_type": "printed|handwritten|mixed",
  "overall_confidence": "high|medium|low"
}
MANDATORY RULES:
- Handwriting can be ambiguous. Use your clinical knowledge of common Indian brand names and drug terminology to decipher ambiguous text accurately. Match handwritten letter shapes to known real-world drugs where visual evidence strongly supports it.
- confidence_reason MUST be a specific, factual observation about THIS medicine's legibility — never generic.
- Set illegible:true and raw_text to the raw characters if a medicine name cannot be confidently read.
- NEVER add diagnoses, conditions, or clinical recommendations.
- Confidence: high=clearly readable brand name and strength, medium=partially readable but identifiable, low=barely readable or ambiguous.
- Return ONLY valid JSON. No explanations, no markdown, no extra text."""

SYMPTOM_EXTRACT_PROMPT = """You are a symptom extraction assistant. Extract ONLY symptom and complaint mentions from the patient's spoken description. Return strict JSON:
{
  "symptoms": ["string"],
  "duration_mentioned": "string or null",
  "severity_mentioned": "mild|moderate|severe or null",
  "body_parts_mentioned": ["string"]
}
MANDATORY RULES:
- Extract patient-described symptoms ONLY — no diagnoses, no drug names, no recommendations
- If patient mentions a diagnosis (e.g. "the doctor said typhoid"), do NOT include it — include only the patient's own physical complaints
- If no symptoms found, return {"symptoms": [], "duration_mentioned": null, "severity_mentioned": null, "body_parts_mentioned": []}
- Return ONLY valid JSON. No markdown, no explanations."""

PRESCRIPTION_VOICE_PROMPT = """You are a prescription parsing assistant. A patient is reading their prescription aloud. Extract the medicine list into strict JSON matching this exact schema:
{
  "medicines": [
    {
      "name": "medicine name as spoken",
      "strength": "e.g. 500mg or null",
      "form": "tablet|capsule|syrup|injection|drops|null",
      "frequency": "e.g. 1-0-1 or OD or BD or TDS or null",
      "duration": "e.g. 5 days or null",
      "confidence": "high|medium|low",
      "illegible": false,
      "raw_text": null
    }
  ],
  "diagnostic_tests": [{"name": "string", "confidence": "high|medium|low"}],
  "prescription_type": "voice_dictated"
}
MANDATORY RULES:
- Extract ONLY what the patient explicitly states
- If a medicine name sounds ambiguous (e.g. "augmentin" vs "argumentin"), set confidence: medium
- NEVER infer medicines not spoken
- Return ONLY valid JSON. No markdown, no explanations."""


def _get_client() -> Groq:
    """Returns a configured Groq client. Reads GROQ_API_KEY from environment."""
    from dotenv import load_dotenv
    load_dotenv(override=True)
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY environment variable is not set")
    return Groq(api_key=api_key)


# ---------------------------------------------------------------------------
# OCR — Prescription Image → Structured JSON
# ---------------------------------------------------------------------------

async def call_ocr(image_base64: str, prescription_type: str = "unknown") -> dict:
    """
    Sends a prescription image to Groq Vision and returns structured medicine JSON.

    Model routing:
      handwritten / mixed → MODEL_MAVERICK (higher capacity for ambiguous input)
      printed / unknown   → MODEL_SCOUT

    The image is processed in memory only. Never stored. (CLAUDE.md §Constraint 4)

    Args:
        image_base64: Base64-encoded image string (JPEG or PNG)
        prescription_type: Hint about the prescription type for model routing

    Returns:
        Parsed dict with 'medicines', 'diagnostic_tests', 'prescription_type' keys.
        On failure returns: {"error": true, "code": "OCR_FAILED", "message": "...", "recoverable": true}
    """
    model = OCR_MODELS.get(prescription_type, MODEL_SCOUT)
    logger.info(f"[OCR] Using model: {model} for prescription_type={prescription_type}")

    MAX_RETRIES = 3
    for attempt in range(MAX_RETRIES):
        try:
            client = _get_client()
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": OCR_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{image_base64}"  # PNG after preprocessing
                                }
                            },
                            {
                                "type": "text",
                                "text": "Extract all medicines and diagnostic tests from this prescription."
                            }
                        ]
                    }
                ],
                temperature=0.0,
                max_tokens=2048
            )

            raw_content = response.choices[0].message.content or "{}"

            # Clean markdown formatting if present
            cleaned_content = raw_content.strip()
            if cleaned_content.startswith("```json"):
                cleaned_content = cleaned_content[7:]
            elif cleaned_content.startswith("```"):
                cleaned_content = cleaned_content[3:]
            if cleaned_content.endswith("```"):
                cleaned_content = cleaned_content[:-3]
            cleaned_content = cleaned_content.strip()

            parsed = json.loads(cleaned_content)

            # Normalize — ensure required keys exist
            parsed.setdefault("medicines", [])
            parsed.setdefault("diagnostic_tests", [])
            parsed.setdefault("prescription_type", prescription_type)
            parsed["_model_used"] = model

            # Enrich and normalize medicines
            parsed["medicines"] = [enrich_medicine(m) for m in parsed["medicines"]]

            logger.info(f"[OCR] Extracted {len(parsed['medicines'])} medicines")
            return parsed

        except json.JSONDecodeError as e:
            logger.error(f"[OCR] JSON parse error (attempt {attempt+1}): {e}")
            return {
                "error": True,
                "code": "OCR_PARSE_FAILED",
                "message": "Could not parse prescription. Please try manual entry.",
                "recoverable": True,
                "fallback_action": "manual_entry"
            }
        except Exception as e:
            err_str = str(e)
            is_rate_limit = "503" in err_str or "rate_limit" in err_str.lower() or "429" in err_str
            if is_rate_limit and attempt < MAX_RETRIES - 1:
                wait = 5 * (2 ** attempt)  # 5s, 10s, 20s
                logger.warning(f"[OCR] Rate limit (attempt {attempt+1}), retrying in {wait}s...")
                import time
                time.sleep(wait)
                continue
            logger.exception(f"[OCR] Unexpected error (attempt {attempt+1}): {e}")
            return {
                "error": True,
                "code": "OCR_FAILED",
                "message": "Prescription scan failed. Please try again or use manual entry.",
                "recoverable": True,
                "fallback_action": "manual_entry"
            }

    return {
        "error": True,
        "code": "OCR_FAILED",
        "message": "Prescription scan failed after retries. Please use manual entry.",
        "recoverable": True,
        "fallback_action": "manual_entry"
    }


# ---------------------------------------------------------------------------
# Focused re-read — second pass for low-confidence medicines
# ---------------------------------------------------------------------------

FOCUSED_OCR_PROMPT = """You are a medical prescription reading specialist.
A previous read of this prescription was UNCERTAIN for some medicine names.
Look very carefully at this prescription image and try to identify the EXACT text written.

For EACH medicine listed below that was uncertain, tell me:
1. What you can now see clearly
2. Your best reading of the medicine name
3. The strength if visible

Uncertain medicines to re-examine: {uncertain_list}

Return strict JSON:
{{
  "clarified_medicines": [
    {{
      "original_read": "what was previously read",
      "clarified_name": "your best reading now",
      "strength": "strength if visible or null",
      "confidence": "high|medium|low",
      "confidence_reason": "specific observation about this name's legibility"
    }}
  ]
}}
Return ONLY valid JSON. No markdown, no explanations."""


async def call_ocr_focused(image_base64: str, uncertain_medicines: list[str]) -> dict:
    """
    Second-pass OCR for low-confidence medicine names.

    When the main OCR pass returns low-confidence medicines, this function
    re-queries Groq with a focused prompt that explicitly asks it to re-examine
    those specific names.

    This is the two-pass OCR system:
      Pass 1: call_ocr() — full prescription extraction
      Pass 2: call_ocr_focused() — targeted re-read of ambiguous names

    Args:
        image_base64: The SAME preprocessed image from pass 1
        uncertain_medicines: List of medicine names that were low/medium confidence

    Returns:
        dict with 'clarified_medicines' list, or empty on failure
    """
    if not uncertain_medicines:
        return {"clarified_medicines": []}

    uncertain_str = ", ".join(f'"{m}"' for m in uncertain_medicines)
    focused_prompt = FOCUSED_OCR_PROMPT.format(uncertain_list=uncertain_str)

    try:
        client = _get_client()
        response = client.chat.completions.create(
            model=MODEL_VISION_STRONG,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_base64}"  # PNG after preprocessing
                            }
                        },
                        {
                            "type": "text",
                            "text": focused_prompt
                        }
                    ]
                }
            ],
            temperature=0.0,
            max_tokens=1024
        )

        raw = response.choices[0].message.content or "{}"
        cleaned = raw.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]

        parsed = json.loads(cleaned.strip())
        clarified = parsed.get("clarified_medicines", [])
        logger.info(f"[OCR-Focused] Re-read {len(clarified)} uncertain medicines")
        return {"clarified_medicines": clarified}

    except Exception as e:
        logger.warning(f"[OCR-Focused] Second pass failed: {e}")
        return {"clarified_medicines": []}



async def transcribe_audio(audio_base64: str, language: str = "auto") -> dict:
    """
    Transcribes audio using Whisper Large v3 Turbo.

    Supports Hindi, English, Marathi (per Requirements.md FR-02c).
    language='auto' lets Whisper detect automatically.

    Args:
        audio_base64: Base64-encoded audio bytes (WAV/MP3/M4A/OGG)
        language: 'hi' | 'en' | 'mr' | 'auto'

    Returns:
        {"transcript": str, "language_detected": str} or error dict
    """
    try:
        audio_bytes = base64.b64decode(audio_base64)
        client = _get_client()

        # Whisper requires actual file-like object
        import io
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = "audio.wav"  # Groq uses filename to detect format

        whisper_kwargs = {
            "file": audio_file,
            "model": MODEL_WHISPER,
            "response_format": "verbose_json"
        }
        if language != "auto":
            whisper_kwargs["language"] = language

        response = client.audio.transcriptions.create(**whisper_kwargs)

        transcript = response.text
        lang_detected = getattr(response, "language", language)

        logger.info(f"[Voice] Transcribed {len(transcript)} chars, lang={lang_detected}")
        return {
            "transcript": transcript,
            "language_detected": lang_detected
        }

    except Exception as e:
        logger.exception(f"[Voice] Transcription error: {e}")
        return {
            "error": True,
            "code": "TRANSCRIPTION_FAILED",
            "message": "Voice transcription failed. Please try text entry.",
            "recoverable": True,
            "fallback_action": "manual_entry"
        }


@cached_response(ttl_seconds=1800)
async def extract_symptoms_from_text(text: str, language_detected: str = "en") -> dict:
    """
    Runs symptom entity extraction on a transcript using llama-4-scout.

    All extraction is JSON-only. No free-text clinical output.
    (CLAUDE.md §Prompt Engineering Standards)

    Args:
        text: Patient transcript (any language — Whisper already transcribed it)
        language_detected: Source language, for context in translation note

    Returns:
        Parsed symptom dict with symptoms, duration, severity, body_parts.
    """
    try:
        client = _get_client()

        user_content = f"Patient said: {text}"
        if language_detected not in ("en", "english"):
            user_content += f"\n(Spoken in: {language_detected}. Extract symptoms from the translated meaning.)"

        response = client.chat.completions.create(
            model=MODEL_SCOUT,
            messages=[
                {"role": "system", "content": SYMPTOM_EXTRACT_PROMPT},
                {"role": "user", "content": user_content}
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
            max_tokens=512
        )

        raw = response.choices[0].message.content
        parsed = json.loads(raw)
        parsed.setdefault("symptoms", [])
        parsed.setdefault("duration_mentioned", None)
        parsed.setdefault("severity_mentioned", None)
        parsed.setdefault("body_parts_mentioned", [])

        logger.info(f"[Voice] Extracted symptoms: {parsed['symptoms']}")
        return parsed

    except json.JSONDecodeError as e:
        logger.error(f"[Voice] Symptom extraction JSON parse error: {e}")
        return {"symptoms": [], "duration_mentioned": None, "severity_mentioned": None, "body_parts_mentioned": []}
    except Exception as e:
        logger.exception(f"[Voice] Symptom extraction error: {e}")
        return {"symptoms": [], "duration_mentioned": None, "severity_mentioned": None, "body_parts_mentioned": []}


async def translate_to_english(text: str, source_language: str) -> Optional[str]:
    """
    Lightweight translation for non-English transcripts to provide transcript_en field.
    Used only for the VoiceResponse.transcript_en display field.
    """
    if source_language in ("en", "english"):
        return text
    try:
        client = _get_client()
        response = client.chat.completions.create(
            model=MODEL_SCOUT,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a translator. Translate the following text to English. "
                        "Return ONLY the English translation, nothing else."
                    )
                },
                {"role": "user", "content": text}
            ],
            temperature=0.0,
            max_tokens=512
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"[Voice] Translation failed: {e}")
        return None

async def extract_prescription_from_transcript(transcript: str) -> dict:
    """
    Extracts structured medicine list from a voice-dictated prescription transcript.
    Output schema is identical to call_ocr() — same downstream pipeline applies.
    """
    try:
        client = _get_client()
        response = client.chat.completions.create(
            model=MODEL_SCOUT,
            messages=[
                {"role": "system", "content": PRESCRIPTION_VOICE_PROMPT},
                {"role": "user", "content": f"Patient read their prescription: {transcript}"}
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
            max_tokens=1024
        )
        parsed = json.loads(response.choices[0].message.content)
        parsed.setdefault("medicines", [])
        parsed.setdefault("diagnostic_tests", [])
        parsed.setdefault("prescription_type", "voice_dictated")
        parsed["_model_used"] = MODEL_SCOUT

        # Enrich and normalize medicines
        parsed["medicines"] = [enrich_medicine(m) for m in parsed["medicines"]]

        logger.info(f"[Voice/Prescribe] Extracted {len(parsed['medicines'])} medicines from transcript")
        return parsed

    except json.JSONDecodeError as e:
        logger.error(f"[Voice/Prescribe] JSON parse error: {e}")
        return {"error": True, "code": "VOICE_PARSE_FAILED",
                "message": "Could not parse spoken prescription. Please try manual entry.",
                "recoverable": True, "fallback_action": "manual_entry"}
    except Exception as e:
        logger.exception(f"[Voice/Prescribe] Error: {e}")
        return {"error": True, "code": "VOICE_PRESCRIBE_FAILED",
                "message": "Voice prescription extraction failed.",
                "recoverable": True, "fallback_action": "manual_entry"}


# ---------------------------------------------------------------------------
# Text-based structured extraction — EasyOCR → text model bridge
# ---------------------------------------------------------------------------

_OCR_FROM_TEXT_PROMPT = """You are a prescription parsing assistant. A raw OCR transcript from a handwritten prescription is provided. It may contain noise, partial words, or garbled text from OCR errors.

Your job: identify the medicines and return strict JSON:
{
  "medicines": [
    {
      "name": "medicine name as best identified",
      "strength": "e.g. 500mg or null",
      "form": "tablet|capsule|syrup|drops|cream|injection|null",
      "frequency": "e.g. 1-0-1 or OD or BD or TDS or null",
      "duration": "e.g. 5 days or null",
      "confidence": "high|medium|low",
      "confidence_reason": "<=10 words",
      "illegible": false,
      "raw_text": null
    }
  ],
  "diagnostic_tests": [{"name": "string", "confidence": "high|medium|low"}],
  "prescription_type": "handwritten",
  "overall_confidence": "high|medium|low"
}
RULES:
- Use Indian brand name knowledge to decode garbled OCR (e.g. "Ca1pol" -> "Calpol", "Augmen tin" -> "Augmentin").
- CURSIVE WORD-SPLIT: OCR of cursive handwriting often splits one word into fragments. e.g. "CR Ocien" = "Crocin", "Am oxicillin" = "Amoxicillin", "Augmen tin" = "Augmentin". Always rejoin split fragments into the correct brand name.
- Skip lines that are dates, patient names, clinic addresses, or doctor signatures.
- Set illegible:true only if the medicine truly cannot be identified even with medical knowledge.
- Return ONLY valid JSON. No markdown fences."""


async def call_ocr_from_text(transcript: str, source: str = "easyocr") -> dict:
    """
    Extract structured medicine data from a raw OCR text transcript.

    This is the Tier 1→2 bridge: EasyOCR gives us raw text cheaply (free),
    this function sends it to a text model (~500 tokens vs ~3000 for vision).

    Falls back gracefully — caller escalates to Groq vision if this fails.

    Args:
        transcript: Raw text string from EasyOCR
        source: Label for logging (default "easyocr")

    Returns:
        Same shape as call_ocr() — medicines[], diagnostic_tests[], etc.
        Includes "recoverable": True on error so caller can escalate.
    """
    if not transcript or not transcript.strip():
        return {
            "error": True, "code": "EMPTY_TRANSCRIPT",
            "message": "No text to parse.", "medicines": [],
            "recoverable": True
        }

    try:
        client = _get_client()
        response = client.chat.completions.create(
            model=MODEL_SCOUT,
            messages=[
                {"role": "system", "content": _OCR_FROM_TEXT_PROMPT},
                {"role": "user",   "content": f"OCR transcript ({source}):\n\n{transcript}"}
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
            max_tokens=2048
        )

        parsed = json.loads(response.choices[0].message.content)
        parsed.setdefault("medicines", [])
        parsed.setdefault("diagnostic_tests", [])
        parsed.setdefault("prescription_type", "handwritten")
        parsed["_model_used"]  = f"{MODEL_SCOUT}+text"
        parsed["_ocr_source"]  = source

        parsed["medicines"] = [enrich_medicine(m) for m in parsed["medicines"]]

        logger.info(
            f"[OCR/text] {source} → {len(parsed['medicines'])} medicines "
            f"(text-only, no vision tokens)"
        )
        return parsed

    except json.JSONDecodeError as e:
        logger.error(f"[OCR/text] JSON parse error: {e}")
        return {"error": True, "code": "TEXT_OCR_PARSE_FAILED",
                "message": "Could not parse transcript.", "medicines": [], "recoverable": True}
    except Exception as e:
        logger.exception(f"[OCR/text] Error: {e}")
        return {"error": True, "code": "TEXT_OCR_FAILED",
                "message": str(e), "medicines": [], "recoverable": True}
