# routers/voice.py
"""
POST /api/voice

Accepts base64-encoded audio, transcribes via Groq Whisper Large v3 Turbo,
then extracts symptom entities via llama-4-scout.

Supports: Hindi (hi), English (en), Marathi (mr), auto-detect.
(Requirements.md FR-02c, FR-02a/b)

CRITICAL (Requirements.md FR-02e):
  The system SHALL NOT infer diagnosis from symptoms under any circumstances.
  Symptom extraction is entity extraction only — no diagnostic inference.

CRITICAL (CLAUDE.md §Prompt Engineering Standards):
  All Groq calls use response_format: {"type": "json_object"}
  Free-text fields are never permitted in extraction outputs.
"""
import logging
from fastapi import APIRouter, HTTPException

from schemas import VoiceRequest, VoiceResponse
from lib.groq_client import transcribe_audio, extract_symptoms_from_text, translate_to_english, extract_prescription_from_transcript

logger = logging.getLogger("prescriptiq.voice")
router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("", response_model=VoiceResponse)
async def voice_symptom_intake(request: VoiceRequest):
    """
    POST /api/voice

    Full pipeline:
      1. Whisper Large v3 Turbo → transcript in source language
      2. LLM symptom extraction → structured symptoms JSON
      3. Optional English translation for transcript_en display

    Language support:
      hi → Hindi
      en → English
      mr → Marathi
      auto → Whisper auto-detection (recommended for mixed-language input)

    The audio is processed in memory only. No audio file is stored.
    """
    if not request.audio_base64:
        raise HTTPException(status_code=400, detail="audio_base64 is required")

    # Step 1: Transcribe audio
    transcription = await transcribe_audio(request.audio_base64, request.language)

    if transcription.get("error"):
        raise HTTPException(
            status_code=503,
            detail={
                "error": True,
                "code": transcription.get("code", "TRANSCRIPTION_FAILED"),
                "message": transcription.get("message", "Voice transcription failed"),
                "recoverable": True,
                "fallback_action": "manual_entry"
            }
        )

    transcript = transcription.get("transcript", "")
    language_detected = transcription.get("language_detected", request.language)

    if not transcript.strip():
        raise HTTPException(
            status_code=422,
            detail={
                "error": True,
                "code": "EMPTY_TRANSCRIPT",
                "message": "No speech detected in the audio. Please try again.",
                "recoverable": True,
                "fallback_action": "manual_entry"
            }
        )

    logger.info(f"[Voice] Transcript ({language_detected}): '{transcript[:80]}...'")

    # Step 2: Extract symptoms (structured JSON — no clinical inference)
    symptoms_data = await extract_symptoms_from_text(transcript, language_detected)

    # Step 3: English translation for transcript_en field (display only)
    transcript_en = None
    if language_detected not in ("en", "english", "English"):
        transcript_en = await translate_to_english(transcript, language_detected)

    # Compute confidence based on transcript length and symptom extraction success
    symptoms_found = symptoms_data.get("symptoms", [])
    if len(symptoms_found) > 0 and len(transcript) > 10:
        confidence = "high"
    elif len(transcript) > 5:
        confidence = "medium"
    else:
        confidence = "low"

    logger.info(f"[Voice] Extracted {len(symptoms_found)} symptoms: {symptoms_found}")

    return VoiceResponse(
        transcript=transcript,
        transcript_en=transcript_en,
        symptoms=symptoms_found,
        duration_mentioned=symptoms_data.get("duration_mentioned"),
        severity_mentioned=symptoms_data.get("severity_mentioned"),
        body_parts_mentioned=symptoms_data.get("body_parts_mentioned", []),
        confidence=confidence,
        language_detected=language_detected
    )

@router.post("/prescribe")
async def voice_prescribe(payload: VoiceRequest):
    """
    Patient reads prescription aloud → same output as OCR.
    Feeds directly into the resolver pipeline.
    """
    if not payload.audio_base64:
        raise HTTPException(status_code=400, detail="audio_base64 is required")

    # Step 1: Transcribe
    transcription = await transcribe_audio(payload.audio_base64, payload.language)
    if transcription.get("error"):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content=transcription)

    transcript = transcription["transcript"]
    lang = transcription.get("language_detected", "en")

    # Step 2: Optional English translation (do this first to get English names for matching)
    transcript_en = await translate_to_english(transcript, lang) if lang not in ("en", "english", "English") else transcript

    # Step 3: Extract medicines from English transcript
    medicines = await extract_prescription_from_transcript(transcript_en)
    if medicines.get("error"):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content=medicines)

    return {
        "transcript": transcript,
        "transcript_en": transcript_en,
        "language_detected": lang,
        **medicines
    }

from pydantic import BaseModel

class SymptomTextRequest(BaseModel):
    text: str

@router.post("/extract-symptoms-text")
async def extract_symptoms_text(payload: SymptomTextRequest):
    """
    POST /api/voice/extract-symptoms-text
    Accepts raw user text input and extracts symptoms via Groq llama-4-scout.
    """
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Text field cannot be empty")
    
    extracted = await extract_symptoms_from_text(payload.text)
    return {"symptoms": extracted.get("symptoms", [])}
