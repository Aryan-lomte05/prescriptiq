# routers/whatsapp.py
"""
POST /api/webhook/whatsapp

Twilio WhatsApp media webhook — PrescriptIQ "Zero-App" zero-friction intake.
Patients forward a prescription photo; the bot replies with a WhatsApp-native
transparency card: medicines, Jan Aushadhi prices, nearest kendra.

Conversation flow
─────────────────
[Photo received]
  → OCR → resolve → check Body for city name (fuzzy)
  → if city found: full card with kendra + Maps link
  → if no city:    card + prompt to reply with city
  → cache resolved data in session (5-min TTL) keyed by From number

[Text received, active session]
  → fuzzy match city → retrieve session → send kendra follow-up reply
  → if city not recognised → prompt with known-cities list

[Text received, no session / greeting]
  → send onboarding prompt

Compliance (CLAUDE.md)
───────────────────────
  - No clinical recommendations in any reply
  - Disclaimer on every card
  - Every figure cited to NPPA / PMBJP source
  - Prescription image processed in memory only, never stored
"""

import os
import time
import base64
import logging
import json
import sqlite3
from pathlib import Path

import httpx
from fastapi import APIRouter, Form, Response, BackgroundTasks
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client

from lib.ocr_utils import preprocess_image_base64
from lib.groq_client import call_ocr, call_ocr_from_text, transcribe_audio, extract_prescription_from_transcript
from lib.easyocr_client import extract_text_easyocr
from lib.qwen_client import call_ocr_qwen
from lib.resolver import resolve_brand, extract_composition, lookup_jan_aushadhi, normalize_salt
from lib.pricing import lookup_nppa_price
from lib.kendra_lookup import find_nearest_kendras
from lib.city_lookup import resolve_city, known_cities_list
from lib.diagnostics import lookup_multiple_tests as lookup_diagnostic_tests

logger = logging.getLogger("prescriptiq.whatsapp")
router = APIRouter(prefix="/webhook/whatsapp", tags=["whatsapp"])

# ---------------------------------------------------------------------------
# Database session store (SQLite) — replaces the previous in-memory dict
# ---------------------------------------------------------------------------

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "prescriptiq.db"


def _cleanup_sessions() -> None:
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM whatsapp_sessions WHERE updated_at < datetime('now', '-24 hours')")
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning(f"Failed to cleanup whatsapp_sessions: {e}")


def _get_session(from_number: str) -> dict | None:
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT context FROM whatsapp_sessions 
            WHERE phone_number = ? AND updated_at >= datetime('now', '-300 seconds')
        """, (from_number,))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return None
        return json.loads(row[0])
    except Exception as e:
        logger.error(f"Error in _get_session: {e}")
        return None


def _set_session(from_number: str, data: dict) -> None:
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO whatsapp_sessions (phone_number, context, updated_at)
            VALUES (?, ?, datetime('now'))
        """, (from_number, json.dumps(data)))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Error in _set_session: {e}")


def _clear_session(from_number: str) -> None:
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM whatsapp_sessions WHERE phone_number = ?", (from_number,))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Error in _clear_session: {e}")


# ---------------------------------------------------------------------------
# Simplified medicine resolution (no allergy/symptom — not available via WA)
# ---------------------------------------------------------------------------
import re

def _compute_doses(frequency: str, duration: str) -> float | None:
    if not frequency or not duration:
        return None
    
    freq_map = {
        "od": 1, "1-0-0": 1, "0-1-0": 1, "0-0-1": 1,
        "bd": 2, "b.i.d": 2, "1-0-1": 2, "1-1-0": 2,
        "tds": 3, "t.i.d": 3, "1-1-1": 3,
        "qid": 4, "q.i.d": 4,
        "ow": 1/7, "weekly": 1/7, "once a week": 1/7
    }
    
    freq_val = None
    f_lower = frequency.lower().strip()
    for k, v in freq_map.items():
        if k in f_lower:
            freq_val = v
            break
            
    if freq_val is None:
        m = re.findall(r'\d+', f_lower)
        if len(m) == 3: # e.g. 1-0-1
            freq_val = sum(int(x) for x in m)
        else:
            return None
            
    d_lower = duration.lower().strip()
    days = None
    m = re.search(r'(\d+)\s*(day|week|month|yr|year)', d_lower)
    if m:
        num = int(m.group(1))
        unit = m.group(2)
        if "day" in unit: days = num
        elif "week" in unit: days = num * 7
        elif "month" in unit: days = num * 30
        elif "year" in unit or "yr" in unit: days = num * 365
    else:
        if "a month" in d_lower or "1 month" in d_lower: days = 30
        elif "a week" in d_lower or "1 week" in d_lower: days = 7
        
    if days is None:
        return None
        
    return freq_val * days

def _resolve_for_whatsapp(medicines: list[dict]) -> list[dict]:
    """
    Runs brand → composition → Jan Aushadhi → NPPA for each medicine.
    Skips allergy, symptom-frequency, and cost projection (no patient
    profile data available in a WhatsApp session).

    Returns a list of dicts ready for _format_card().
    """
    results = []
    for med in medicines:
        if med.get("illegible"):
            results.append({
                "name": med.get("raw_text") or "Illegible",
                "illegible": True,
                "composition": [],
                "jan_aushadhi": {},
                "nppa": {},
            })
            continue

        name = med.get("name", "")
        strength = med.get("strength")
        form = med.get("form")
        frequency = med.get("frequency")
        duration = med.get("duration")

        # Step 1 — Brand resolution
        brand_res = resolve_brand(name)
        matched = brand_res.get("match")

        if matched:
            raw_comp = extract_composition(matched)
            composition = raw_comp if raw_comp else [{"salt": name, "strength": strength or ""}]
            branded_price = matched.get("price_inr", matched.get("price_per_strip"))
            branded_units = matched.get("units_per_strip", 10)
        else:
            composition = [{"salt": name, "strength": strength or ""}]
            branded_price = None
            branded_units = 10

        # Step 2 — Jan Aushadhi lookup
        ja = lookup_jan_aushadhi(composition, form=form)
        generic_price = ja.get("mrp_per_strip")
        generic_units = ja.get("units_per_strip", 10)

        # Step 3 — NPPA ceiling price
        primary_salt = normalize_salt(composition[0]["salt"]) if composition else normalize_salt(name)
        primary_strength = composition[0].get("strength", "") if composition else (strength or "")
        nppa = lookup_nppa_price(primary_salt, primary_strength, form)

        price_diff = None
        if branded_price is not None and generic_price is not None:
            price_diff = round(branded_price - generic_price, 2)

        course_cost_branded = None
        course_cost_generic = None
        course_saving = None

        doses = _compute_doses(frequency, duration)
        if doses:
            if branded_price is not None:
                course_cost_branded = round((branded_price / branded_units) * doses, 2)
            if generic_price is not None:
                course_cost_generic = round((generic_price / generic_units) * doses, 2)
            if course_cost_branded is not None and course_cost_generic is not None:
                course_saving = round(course_cost_branded - course_cost_generic, 2)

        results.append({
            "name": name,
            "strength": strength,
            "composition": composition,
            "jan_aushadhi": ja,
            "nppa": nppa,
            "resolution_state": brand_res.get("resolution_state", "no_match"),
            "suggested_name": brand_res.get("suggested_name"),
            "confidence": med.get("confidence", "high"),
            "illegible": med.get("illegible", False),
            
            "frequency": frequency,
            "duration": duration,
            "branded_price": branded_price,
            "generic_price": generic_price,
            "price_difference_per_strip": price_diff,
            "course_cost_branded": course_cost_branded,
            "course_cost_generic": course_cost_generic,
            "course_saving": course_saving
        })

    return results


# ---------------------------------------------------------------------------
# WhatsApp text card formatter
# ---------------------------------------------------------------------------

_NUMBER_EMOJI = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]


def _format_card(resolved: list[dict], kendra: dict | None = None, city: str | None = None, resolved_diagnostics: list[dict] | None = None) -> str:
    """
    Formats resolved medicine data as a WhatsApp-native text card.
    """
    lines = [
        "🩺 *PrescriptIQ Transparency Card*",
        ""
    ]

    for i, med in enumerate(resolved):
        emoji = _NUMBER_EMOJI[i] if i < len(_NUMBER_EMOJI) else f"{i + 1}."
        name = med.get("name", "Unknown")
        strength = med.get("strength") or ""
        display = f"{name} {strength}".strip()

        if med.get("illegible"):
            lines.append(f"{emoji} _(illegible — {name})_")
            lines.append("")
            continue

        lines.append(f"{emoji} *{display}*")

        brand_p = med.get("branded_price")
        gen_p = med.get("generic_price")
        diff_p = med.get("price_difference_per_strip")
        dur = med.get("duration")
        c_save = med.get("course_saving")

        if brand_p is not None:
            lines.append(f"   Brand: ₹{brand_p:.2f}/strip")
        else:
            lines.append(f"   Brand: _Not listed_")

        if gen_p is not None:
            drug_code = med.get("jan_aushadhi", {}).get("drug_code", "")
            code_str = f" _(Code: {drug_code})_" if drug_code else ""
            lines.append(f"   Generic: ₹{gen_p:.2f}/strip{code_str}")
        else:
            lines.append(f"   Generic: _No public generic listed_")

        if diff_p is not None:
            lines.append(f"   Save: ₹{diff_p:.2f}/strip")

        if dur:
            lines.append(f"   Duration: {dur}")

        if c_save is not None:
            lines.append(f"   Course saving: ₹{c_save:.2f}")

        lines.append("")

    # ── Kendra section ─────────────────────────────────────────────────────
    if kendra:
        k_lat = kendra.get("lat")
        k_lng = kendra.get("lng")
        maps_url = (
            f"https://maps.google.com/?q={k_lat},{k_lng}"
            if k_lat and k_lng else ""
        )
        lines += [
            "🏥 *Nearest Jan Aushadhi Kendra*",
            f"   *{kendra.get('name', '')}*",
        ]
        if kendra.get("address"):
            lines.append(f"   {kendra['address']}")
        dist = kendra.get("distance_km")
        if dist is not None:
            lines.append(f"   📍 {dist} km from city centre")
        if maps_url:
            lines.append(f"   🗺 {maps_url}")
        lines.append("")
    else:
        # No city yet — ask for it
        lines += [
            "📍 *Reply with your city* to find the nearest",
            "   Jan Aushadhi Kendra (e.g. _Mumbai, Delhi, Pune_)",
            "",
        ]

    # ── Diagnostics section ────────────────────────────────────────────────
    if resolved_diagnostics:
        lines.append("🔬 *Diagnostic Tests (CGHS Ceiling Rates)*")
        total = 0.0
        for d in resolved_diagnostics:
            if d.get("found"):
                rate = d.get("cghs_ceiling_rate")
                cat = d.get("category", "")
                name = d.get("name", d.get("input_name", ""))
                rate_str = f"₹{rate:.0f}" if rate is not None else "see CGHS list"
                lines.append(f"   • *{name}*: {rate_str} _{cat}_")
                if rate:
                    total += rate
            else:
                name = d.get("name", d.get("input_name", ""))
                lines.append(f"   • {name}: _Not in CGHS rate list_")
        if total > 0:
            lines.append(f"   *Total panel: ₹{total:.0f}* _(CGHS ceiling)_")
        lines += [
            "   _Source: CGHS Rate List 2023-24 (MoHFW)_",
            ""
        ]

    # ── Footer ─────────────────────────────────────────────────────────────
    lines += [
        "─────────────────────",
        "ℹ️ _Public information only. Not medical advice._",
        "_Data: NPPA IPDMS March 2025 · PMBJP Catalog 2025 · CGHS 2023-24_",
    ]

    return "\n".join(lines)


def _format_review_list(medicines: list[dict]) -> str:
    lines = [
        f"📝 *I found {len(medicines)} medicines.*",
        "One may need your confirmation before I check public prices:",
        ""
    ]
    for i, m in enumerate(medicines, 1):
        name = m.get("name", "Unknown")
        if m.get("illegible"):
            name = f"(illegible - {name})"
        
        # Include resolver suggestion if available
        suggestion = m.get("suggested_name")
        if suggestion:
            lines.append(f"{i}. {name} _({suggestion})_")
        else:
            lines.append(f"{i}. {name}")
    
    lines += [
        "",
        "Reply with:",
        "• *<number> <new name>* to edit (e.g. _1 Paracetamol 500_)",
        "• *add <name>* to add (e.g. _add Vitamin C_)",
        "• *remove <number>* to delete (e.g. _remove 2_)",
        "• *done* when finished"
    ]
    return "\n".join(lines)


def _twiml(text: str) -> Response:
    """Wraps text in a TwiML MessagingResponse and returns an XML FastAPI Response."""
    mr = MessagingResponse()
    mr.message(text)
    return Response(content=str(mr), media_type="application/xml")

def _send_whatsapp_message(to_number: str, text: str) -> None:
    """Sends a WhatsApp message via Twilio REST API (used by background tasks)."""
    sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")
    from_number = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
    
    if not sid or not token:
        logger.error("[WA] Twilio credentials missing, cannot send background message.")
        return
        
    try:
        client = Client(sid, token)
        # Split message if it's too long (Twilio limit is 1600 chars, but practically best to stay under ~1500)
        chunks = [text[i:i+1500] for i in range(0, len(text), 1500)]
        for chunk in chunks:
            client.messages.create(
                from_=from_number,
                body=chunk,
                to=to_number
            )
            time.sleep(0.5) # Slight delay between chunks
    except Exception as e:
        logger.error(f"[WA] Failed to send message via Twilio Client: {e}")


# ---------------------------------------------------------------------------
# Webhook endpoint
# ---------------------------------------------------------------------------

@router.post("")
async def whatsapp_webhook(
    background_tasks: BackgroundTasks,
    From: str = Form(...),
    Body: str = Form(""),
    NumMedia: int = Form(0),
    MediaUrl0: str = Form(None),
    MediaContentType0: str = Form(None),
):
    """
    POST /api/webhook/whatsapp

    Twilio sends this when a WhatsApp message arrives.
    Must respond with TwiML XML (not JSON).
    Heavy OCR operations are pushed to background tasks to avoid Twilio's 15s timeout.
    """
    _cleanup_sessions()
    fields = {
        "From": From,
        "Body": Body,
        "NumMedia": NumMedia,
        "MediaUrl0": MediaUrl0,
        "MediaContentType0": MediaContentType0,
    }
    logger.info(f"Twilio inbound: {fields}")

    # ── Branch 1: Prescription media received ─────────────────────────────
    if NumMedia > 0 and MediaUrl0:
        if MediaContentType0 and MediaContentType0.startswith("audio/"):
            background_tasks.add_task(_handle_audio, From, Body, MediaUrl0)
            return _twiml("🎤 *Processing audio...*\nI am transcribing your voice note and finding prices. This usually takes 5-10 seconds.")
        else:
            background_tasks.add_task(_handle_image, From, Body, MediaUrl0)
            return _twiml("📸 *Prescription received!*\nScanning handwriting and fetching NPPA/Jan Aushadhi prices... this usually takes 10-20 seconds. Please wait.")

    # ── Branch 2: Text-only, active session → handle review or city ──────────────
    session = _get_session(From)
    if session and Body.strip():
        if "state" not in session:
            session["state"] = "city"  # Fallback for older sessions
        return _handle_text_reply(From, Body, session)

    # ── Branch 3: Greeting / onboarding ───────────────────────────────────
    return _twiml(
        "👋 *Welcome to PrescriptIQ*\n\n"
        "📸 *Send a photo of your prescription* OR 🎤 *Send a voice note reading out your medicines* to receive:\n"
        "• Generic composition of each medicine\n"
        "• Jan Aushadhi equivalent price\n"
        "• Government NPPA ceiling price\n"
        "• Nearest Jan Aushadhi Kendra\n\n"
        "_Tip: include your city as a caption (e.g. 'Mumbai') for\n"
        "an instant kendra location and Maps link._\n\n"
        "_Public information only. Not medical advice._"
    )


async def _handle_image(from_number: str, body: str, media_url: str):
    """Downloads, OCRs, resolves and pushes the transparency card via Twilio API."""

    # Download image with Twilio auth
    sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            r = await client.get(media_url, auth=(sid, token))
        r.raise_for_status()
        image_b64 = base64.b64encode(r.content).decode()
    except Exception as e:
        logger.exception(f"[WA] Media download error: {e}")
        _send_whatsapp_message(from_number, "I couldn't fetch the image from WhatsApp. Please resend it as a photo, not as a file or document.")
        return

    medicines = []
    diagnostic_test_names = []

    # ── Tier 1: EasyOCR (local, free) ─────────────────────────────────────────
    try:
        easy = extract_text_easyocr(image_b64)
        if easy.get("available") and not easy.get("should_escalate"):
            logger.info(f"[WA] EasyOCR conf={easy['avg_confidence']:.2f} → text model")
            text_result = await call_ocr_from_text(easy["full_text"], source="easyocr")
            if not text_result.get("error") and text_result.get("medicines"):
                medicines = text_result["medicines"]
                logger.info(f"[WA] Tier 1 OK — {len(medicines)} medicines, Groq NOT called")
        else:
            logger.info(
                f"[WA] EasyOCR {'unavailable' if not easy.get('available') else f'low-conf ({easy.get("avg_confidence",0):.2f})'}"
                f" → escalating to Groq vision"
            )
    except Exception as e:
        logger.warning(f"[WA] EasyOCR failed ({e}) → escalating to Groq vision")

    # ── Tier 2: Groq vision ──────────────────────────────────────────────────
    groq_confidence = None
    if not medicines:
        processed_b64 = preprocess_image_base64(image_b64)
        try:
            ocr_result = await call_ocr(processed_b64, "unknown")
            if not ocr_result.get("error") and ocr_result.get("medicines"):
                medicines = ocr_result["medicines"]
                groq_confidence = ocr_result.get("overall_confidence", "medium")
                diagnostic_tests = ocr_result.get("diagnostic_tests", [])
                diagnostic_test_names = [t.get("name") for t in diagnostic_tests if t.get("name")]
                logger.info(f"[WA] Tier 2 Groq: {len(medicines)} medicines, conf={groq_confidence}")
        except Exception as e:
            logger.warning(f"[WA] Groq vision error: {e}")

    # ── Tier 3: Qwen2.5-VL-72B (only if Groq returned nothing or low confidence) ──
    import os as _os
    _qwen_available = bool(_os.getenv("OPENROUTER_API_KEY"))
    _needs_qwen = not medicines or groq_confidence == "low"

    if _needs_qwen and _qwen_available:
        logger.info("[WA] Tier 3 Qwen2.5-VL escalation")
        try:
            qwen_result = await call_ocr_qwen(processed_b64 if medicines is not None else preprocess_image_base64(image_b64), "unknown")
            if not qwen_result.get("error") and qwen_result.get("medicines"):
                medicines = qwen_result["medicines"]
                diagnostic_tests = qwen_result.get("diagnostic_tests", [])
                diagnostic_test_names = [t.get("name") for t in diagnostic_tests if t.get("name")]
                logger.info(f"[WA] Tier 3 Qwen: {len(medicines)} medicines")
        except Exception as e:
            logger.warning(f"[WA] Qwen escalation failed: {e}")

    if not medicines:
        _send_whatsapp_message(from_number, 
            "📷 *Could not detect medicines on this image.*\n\n"
            "Tips:\n"
            "• Use bright, even lighting\n"
            "• Avoid glare and shadows\n"
            "• Include the full prescription in frame\n"
            "• Send as a photo, not a document"
        )
        return

    _process_extracted_medicines(from_number, body, medicines, diagnostic_test_names=diagnostic_test_names or None)

async def _handle_audio(from_number: str, body: str, media_url: str):
    """Downloads audio, transcribes it, extracts medicines, and pushes transparency card."""
    sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            r = await client.get(media_url, auth=(sid, token))
        r.raise_for_status()
        audio_b64 = base64.b64encode(r.content).decode()
    except Exception as e:
        logger.exception(f"[WA] Media download error: {e}")
        _send_whatsapp_message(from_number, "I couldn't fetch the audio from WhatsApp. Please resend the voice note.")
        return

    transcript_result = await transcribe_audio(audio_b64)
    if transcript_result.get("error"):
        _send_whatsapp_message(from_number, "❌ Voice transcription failed. Please try again.")
        return
    
    transcript = transcript_result.get("transcript", "")
    if not transcript.strip():
        _send_whatsapp_message(from_number, "🎤 *Could not detect any speech.* Please try recording again.")
        return

    extract_result = await extract_prescription_from_transcript(transcript)
    if extract_result.get("error") or not extract_result.get("medicines"):
        _send_whatsapp_message(from_number, "🎤 *Could not detect medicines from your voice note.*\nPlease speak clearly and list your medicines.")
        return

    _process_extracted_medicines(from_number, body, extract_result["medicines"])


def _process_extracted_medicines(from_number: str, body: str, medicines: list[dict], diagnostic_test_names: list[str] | None = None) -> None:
    """Shared pipeline: resolve medicines, check review threshold, format card/city and send via Twilio Client."""
    try:
        resolved = _resolve_for_whatsapp(medicines)
    except Exception as e:
        logger.exception(f"[WA] Resolve error: {e}")
        resolved = [
            {"name": m.get("name", "Unknown"), "composition": [], "jan_aushadhi": {}, "nppa": {}, "confidence": m.get("confidence"), "resolution_state": "no_match"}
            for m in medicines
        ]

    # Check if user sent city as caption
    city_info = resolve_city(body) if body.strip() else None

    needs_review = any(
        m.get("confidence") in ("low", "medium") or 
        m.get("illegible") or 
        m.get("resolution_state") in ("variant_ambiguous", "salt_match", "no_match")
        for m in resolved
    )

    # Lookup CGHS rates for any diagnostic tests from OCR
    resolved_diagnostics = None
    if diagnostic_test_names:
        try:
            resolved_diagnostics = lookup_diagnostic_tests(diagnostic_test_names)
            logger.info(f"[WA] Resolved {len(resolved_diagnostics)} diagnostic tests via CGHS")
        except Exception as e:
            logger.warning(f"[WA] Diagnostics lookup failed (non-fatal): {e}")

    if needs_review:
        _set_session(from_number, {
            "state": "review",
            "medicines": resolved,
            "city_info": city_info,
            "diagnostic_test_names": diagnostic_test_names or []
        })
        _send_whatsapp_message(from_number, _format_review_list(resolved))
        return

    kendra = None
    city_name = None
    if city_info:
        kendras = find_nearest_kendras(city_info["pincode"], n=1)
        kendra = kendras[0] if kendras else None
        city_name = city_info["city"]
        logger.info(f"[WA] City from caption: {city_name} (score={city_info['match_score']})")

    # Format and reply
    card_text = _format_card(resolved, kendra=kendra, city=city_name, resolved_diagnostics=resolved_diagnostics)

    if not city_info:
        _set_session(from_number, {
            "state": "city",
            "resolved": resolved,
            "diagnostic_test_names": diagnostic_test_names or []
        })

    _send_whatsapp_message(from_number, card_text)


def _handle_text_reply(from_number: str, body: str, session: dict) -> Response:
    """Handles a text reply: either OCR review correction or city lookup."""
    state = session.get("state")

    if state == "review":
        medicines = session.get("medicines", [])
        city_info = session.get("city_info")
        
        lines = [line.strip() for line in body.split("\n") if line.strip()]
        done_flag = False
        valid_commands = 0

        for line in lines:
            if line.lower() == "done":
                done_flag = True
                continue

            parts = line.split(" ", 1)
            cmd = parts[0].lower().replace(".", "") # so "1." becomes "1"

            if cmd == "add" and len(parts) > 1:
                medicines.append({"name": parts[1].strip()})
                valid_commands += 1
            elif cmd == "remove" and len(parts) > 1 and parts[1].strip().isdigit():
                idx = int(parts[1].strip()) - 1
                if 0 <= idx < len(medicines):
                    medicines.pop(idx)
                    valid_commands += 1
            elif cmd.isdigit() and len(parts) > 1:
                idx = int(cmd) - 1
                if 0 <= idx < len(medicines):
                    medicines[idx]["name"] = parts[1].strip()
                    medicines[idx]["illegible"] = False
                    medicines[idx]["confidence"] = "high"
                    valid_commands += 1

        if done_flag:
            try:
                resolved = _resolve_for_whatsapp(medicines)
            except Exception as e:
                logger.exception(f"[WA] Resolve error: {e}")
                resolved = [{"name": m.get("name", "Unknown"), "composition": [], "jan_aushadhi": {}, "nppa": {}} for m in medicines]

            kendra = None
            city_name = None
            if city_info:
                kendras = find_nearest_kendras(city_info["pincode"], n=1)
                kendra = kendras[0] if kendras else None
                city_name = city_info["city"]
                _clear_session(from_number)
            else:
                _set_session(from_number, {"state": "city", "resolved": resolved})

            card_text = _format_card(resolved, kendra=kendra, city=city_name)
            return _twiml(card_text)

        if valid_commands == 0 and not done_flag:
            return _twiml("❓ I didn't understand that command.\n\n" + _format_review_list(medicines))

        # Update session and reply with updated list
        _set_session(from_number, {"state": "review", "medicines": medicines, "city_info": city_info})
        return _twiml(_format_review_list(medicines))

    # --- City lookup state ---
    city_info = resolve_city(body)

    if not city_info:
        known = known_cities_list()
        return _twiml(
            f"❓ Couldn't match *{body.strip()}* to a city in our kendra directory.\n\n"
            f"Try one of these:\n_{known}_"
        )

    kendras = find_nearest_kendras(city_info["pincode"], n=1)
    _clear_session(from_number)

    if not kendras:
        return _twiml(
            f"📍 No kendra data for *{city_info['city']}* in our current directory.\n"
            f"Visit _janaushadhi.gov.in/store-locator_ for the full national directory."
        )

    kendra = kendras[0]
    k_lat = kendra.get("lat")
    k_lng = kendra.get("lng")
    maps_url = f"https://maps.google.com/?q={k_lat},{k_lng}" if k_lat and k_lng else ""

    lines = [
        f"🏥 *Nearest Jan Aushadhi Kendra — {city_info['city']}*",
        "",
        f"*{kendra.get('name', '')}*",
    ]
    if kendra.get("address"):
        lines.append(kendra["address"])
    dist = kendra.get("distance_km")
    if dist is not None:
        lines.append(f"📍 {dist} km from city centre")
    if maps_url:
        lines.append(f"🗺 {maps_url}")
    lines += [
        "",
        "_Generic medicines at Jan Aushadhi Kendras are typically_",
        "_50–80% cheaper than branded equivalents._",
        "",
        "_Source: PMBJP Kendra Directory March 2025_",
    ]

    return _twiml("\n".join(lines))
