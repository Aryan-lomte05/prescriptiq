# routers/voice.py
"""
POST /api/voice/prescribe — the patient reads their medicines aloud (any
language Whisper supports). Groq free tier; audio is processed in memory only.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException

from lib.groq_client import extract_prescription_from_transcript, transcribe_audio
from lib.ratelimit import limiter
from schemas import VoiceRequest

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


@router.post("/prescribe", dependencies=[voice_limit])
async def voice_prescribe(req: VoiceRequest):
    transcript, lang = await _transcribe(req)
    r = await extract_prescription_from_transcript(transcript)
    if r.get("error"):
        _fail(503, r["code"], r["message"])
    return {"transcript": transcript, "language_detected": lang, **r}
