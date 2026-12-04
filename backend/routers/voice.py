# routers/voice.py
"""
Voice intake (Groq Whisper, free tier). Audio is processed in memory only.

POST /api/voice                        symptoms in the patient's own words
POST /api/voice/prescribe              patient reads the prescription aloud
POST /api/voice/extract-symptoms-text  typed symptoms -> structured list
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from lib.groq_client import extract_prescription_from_transcript, extract_symptoms, transcribe_audio
from lib.ratelimit import limiter
from schemas import VoiceRequest, VoiceResponse

logger = logging.getLogger("prescriptiq.voice")
router = APIRouter(prefix="/voice", tags=["voice"])
voice_limit = Depends(limiter("voice", 40))


def _fail(status: int, code: str, message: str):
    raise HTTPException(status_code=status, detail={
        "error": True, "code": code, "message": message,
        "recoverable": True, "fallback_action": "manual_entry"})


async def _transcribe(req: VoiceRequest) -> tuple[str, str]:
    t = await transcribe_audio(req.audio_base64, req.language, req.filename)
    if t.get("error"):
        _fail(503, t["code"], t["message"])
    if not t["transcript"]:
        _fail(422, "EMPTY_TRANSCRIPT", "No speech was heard. Please try again.")
    return t["transcript"], t["language_detected"] or req.language


@router.post("", response_model=VoiceResponse, dependencies=[voice_limit])
async def voice_symptom_intake(req: VoiceRequest):
    transcript, lang = await _transcribe(req)
    s = await extract_symptoms(transcript)
    return VoiceResponse(
        transcript=transcript,
        transcript_en=None if str(lang).lower() in ("en", "english") else s["transcript_en"],
        symptoms=s["symptoms"], duration_mentioned=s["duration_mentioned"],
        severity_mentioned=s["severity_mentioned"], body_parts_mentioned=s["body_parts_mentioned"],
        confidence="high" if s["symptoms"] else "low", language_detected=str(lang),
    )


@router.post("/prescribe", dependencies=[voice_limit])
async def voice_prescribe(req: VoiceRequest):
    transcript, lang = await _transcribe(req)
    r = await extract_prescription_from_transcript(transcript)
    if r.get("error"):
        _fail(503, r["code"], r["message"])
    return {"transcript": transcript, "language_detected": lang, **r}


class SymptomText(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


@router.post("/extract-symptoms-text", dependencies=[voice_limit])
async def extract_symptoms_text(payload: SymptomText):
    s = await extract_symptoms(payload.text)
    return {"symptoms": s["symptoms"]}
