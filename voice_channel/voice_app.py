# voice_channel/voice_app.py
import os
import json
import re
import uuid
import sys
import logging
import io
import time
import requests
from flask import Flask, request, Response, jsonify
from flask_cors import CORS
from twilio.twiml.voice_response import VoiceResponse, Gather, Play, Say
from dotenv import load_dotenv
from google import genai
from google.genai import types
import sqlite3
from pathlib import Path

# Setup Path to import backend/lib modules
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
sys.path.append(str(PROJECT_ROOT))

from backend.lib.voice_matching.resolver import resolve_brand, lookup_jan_aushadhi, lookup_nppa_price, normalize_salt
from backend.lib.voice_pricing.cost_calc import calculate_cost_projection, humanize_saving
from backend.lib.voice_symptoms.frequency import get_symptom_drug_frequency
from backend.lib.kendra_lookup import find_nearest_kendras

# Load environment variables
load_dotenv(dotenv_path=CURRENT_DIR / ".env")

REQUIRED_ENV_VARS = [
    "GEMINI_API_KEY", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", 
    "TWILIO_PHONE_NUMBER", "ELEVENLABS_API_KEY", "BASE_URL"
]
missing_vars = [var for var in REQUIRED_ENV_VARS if not os.getenv(var)]
if missing_vars:
    raise RuntimeError(f"CRITICAL: Missing environment variables: {', '.join(missing_vars)}")

# Flask setup
app = Flask(__name__)
CORS(app)
DB_PATH = CURRENT_DIR / "voice_intake.db"

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("prescriptiq.voice_app")

# Gemini Client
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

BANNED_PHRASES = [
    "unusual", "wrong", "incorrect", "unnecessary", "concerning",
    "unsafe", "contraindicated", "do not take", "should not take",
    "stop taking", "switch to", "you should", "i recommend", "dangerous"
]

GEMINI_PROMPT = """You are a prescription parsing assistant. Extract symptom and medicine mentions from the patient's spoken audio.
Return ONLY valid JSON matching this schema (no markdown, no backticks, no preamble):
{
  "transcript": "verbatim transcript as spoken",
  "transcript_en": "English translation",
  "medicines": [{
    "name": "exact text as said",
    "strength": "string or null (e.g. 500mg or 625mg)",
    "form": "tablet|capsule|syrup|injection|drops|cream|null",
    "frequency": "e.g. 1-0-1 or OD or BD or TDS, or null",
    "duration": "e.g. 5 days, or null",
    "confidence": "high|medium|low",
    "illegible": false,
    "raw_text": null
  }],
  "symptoms": ["string"],
  "duration_mentioned": "string or null",
  "severity_mentioned": "mild|moderate|severe or null",
  "body_parts_mentioned": ["string"],
  "overall_confidence": "high|medium|low"
}
Rules:
- Extract ONLY what is actually said. Never infer or add a medicine, symptom, or diagnosis not explicitly spoken.
- If the patient mentions a doctor's diagnosis ("doctor said typhoid"), do NOT include it as a symptom — only the patient's own stated complaints.
- If a medicine name is unclear in the audio, set illegible:true and raw_text to your best phonetic guess.
- NEVER include clinical commentary, recommendations, or diagnoses in the output.
"""

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def compliance_check(text: str) -> str:
    """Verify that no banned phrases exist in the output text block."""
    text_lower = text.lower()
    for phrase in BANNED_PHRASES:
        if phrase in text_lower:
            logger.warning(f"Compliance check failed: Triggered banned phrase '{phrase}'")
            raise ValueError(f"Banned phrase detected: '{phrase}'")
    return text

def parse_doses_per_day(frequency: str) -> int:
    """Parse doses per day from a frequency notation."""
    freq = (frequency or "").upper().strip()
    if not freq:
        return 1
    if "OD" in freq or "HS" in freq or "NOCTE" in freq:
        return 1
    if "BD" in freq:
        return 2
    if "TDS" in freq:
        return 3
    if "QID" in freq:
        return 4
    # Check split X-Y-Z
    parts = freq.split("-")
    if len(parts) == 3:
        try:
            return sum(1 for p in parts if p.strip() != '0')
        except Exception:
            pass
    return 1  # Safe default

def parse_course_days(duration: str) -> int:
    """Extract integer number of days from duration string."""
    dur = (duration or "").lower().strip()
    if not dur:
        return 5  # default course duration
    match = re.search(r'\d+', dur)
    if match:
        return int(match.group())
    return 5

def generate_tts(text: str) -> bytes:
    """Generate synthesized speech using ElevenLabs multilingual model."""
    headers = {
        "xi-api-key": os.getenv("ELEVENLABS_API_KEY"),
        "Content-Type": "application/json"
    }
    voice_id = "pNInz6obpgDQGcFmaJgB"
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}
    }
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        json=payload, headers=headers, timeout=12
    )
    r.raise_for_status()
    return r.content

# ── INBOUND CALL HANDLER ──────────────────────────────

@app.route("/voice", methods=["POST"])
def voice_entry():
    """Twilio entry webhook. Gathers symptoms and prescription voice recording."""
    resp = VoiceResponse()
    session_id = str(uuid.uuid4())
    
    # Greet in both Hindi and English
    greeting = (
        "Namaste! PrescriptIQ me aapka swagat hai. "
        "Apni prescription aur symptoms batiye beep ke baad. "
        "Welcome to PrescriptIQ. Please speak your symptoms and prescription details after the beep."
    )
    resp.say(greeting, voice="alice", language="en-IN")
    
    # Record user speech. Pass session ID in recording action
    resp.record(
        max_length=40,
        action=f"/handle-recording?session={session_id}",
        transcribe=False,
        play_beep=True,
        timeout=3
    )
    return Response(str(resp), mimetype="text/xml")

# ── RECORDING HANDLER ────────────────────────────────

@app.route("/handle-recording", methods=["POST"])
def handle_recording():
    """Downloads Twilio WAV file in-memory, calls Gemini 2.5 Flash, and asks for pincode."""
    recording_url = request.form.get("RecordingUrl")
    caller = request.form.get("From", "unknown")
    session_id = request.args.get("session", str(uuid.uuid4()))
    
    resp = VoiceResponse()
    if not recording_url:
        logger.warning(f"Session {session_id}: No recording URL found in request.")
        resp.say("Maaf kijiye, humne aapki aawaz nahi suni. Kripya phir se koshish karein.", voice="alice", language="hi-IN")
        resp.say("Sorry, we did not catch any audio. Please call again.", voice="alice", language="en-IN")
        return Response(str(resp), mimetype="text/xml")

    # Download recorded MP3 into memory (strictly no disk writes)
    try:
        auth = (os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
        audio_url = recording_url + ".mp3"
        r = requests.get(audio_url, auth=auth, timeout=10)
        r.raise_for_status()
        audio_bytes = r.content
    except Exception as e:
        logger.exception(f"Session {session_id}: Failed to download Twilio recording: {e}")
        resp.say("Maaf kijiye, hum data prapt nahi kar sake. Kripya thodi der baad koshish karein.", voice="alice", language="hi-IN")
        return Response(str(resp), mimetype="text/xml")

    # Pass bytes directly to Gemini 2.5 Flash
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                GEMINI_PROMPT,
                types.Part.from_bytes(data=audio_bytes, mime_type='audio/mp3')
            ]
        )
        raw_text = response.text.strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.split("```")[1]
            if raw_text.startswith("json"):
                raw_text = raw_text[4:]
        data = json.loads(raw_text.strip())
    except Exception as e:
        logger.exception(f"Session {session_id}: Gemini multimodal parse failed: {e}")
        resp.say("Maaf kijiye, kripya thodi der baad phir koshish karein.", voice="alice", language="hi-IN")
        resp.say("Sorry, please try again later.", voice="alice", language="en-IN")
        return Response(str(resp), mimetype="text/xml")
    finally:
        # Delete audio bytes from memory immediately after Gemini call returns
        del audio_bytes

    # Log call session to SQLite database
    try:
        conn = get_db()
        conn.execute(
            """INSERT INTO call_sessions (
                session_id, caller_phone, transcript, transcript_en, 
                overall_confidence, symptoms_json, duration_mentioned, 
                severity_mentioned, body_parts_mentioned_json, medicines_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id, caller, data.get("transcript"), data.get("transcript_en"),
                data.get("overall_confidence"), json.dumps(data.get("symptoms", [])),
                data.get("duration_mentioned"), data.get("severity_mentioned"),
                json.dumps(data.get("body_parts_mentioned", [])), json.dumps(data.get("medicines", []))
            )
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.exception(f"Session {session_id}: Failed to save call session database log: {e}")

    # Twilio Gather step for Pincode
    gather = Gather(numDigits=6, action=f"/handle-pincode?session={session_id}", timeout=10, method="POST", finishOnKey="#")
    gather.say("Apna chheh anko ka pin code dial kijiye.", voice="alice", language="hi-IN")
    gather.say("Please dial your 6 digit pin code.", voice="alice", language="en-IN")
    resp.append(gather)
    
    # Fallback redirect if no digit gathered
    resp.redirect(f"/handle-recording?session={session_id}", method="POST")
    return Response(str(resp), mimetype="text/xml")

# ── PINCODE HANDLER ──────────────────────────────────

@app.route("/handle-pincode", methods=["POST"])
def handle_pincode():
    """Handles gathered pincode, executes resolve pipeline, filters text, calls TTS, and plays output."""
    session_id = request.args.get("session")
    pincode = request.form.get("Digits", "").strip()
    resp = VoiceResponse()

    if len(pincode) != 6 or not pincode.isdigit():
        gather = Gather(numDigits=6, action=f"/handle-pincode?session={session_id}", timeout=10, method="POST", finishOnKey="#")
        gather.say("Galat pin code. Kripya apna sahi chheh anko ka pin code batiye.", voice="alice", language="hi-IN")
        gather.say("Invalid pin code. Please enter your correct 6 digit pin code.", voice="alice", language="en-IN")
        resp.append(gather)
        return Response(str(resp), mimetype="text/xml")

    # Fetch call session data
    try:
        conn = get_db()
        row = conn.execute("SELECT * FROM call_sessions WHERE session_id = ?", (session_id,)).fetchone()
        conn.close()
    except Exception as e:
        logger.exception(f"Session {session_id}: DB connection failed: {e}")
        resp.say("Maaf kijiye, kripya thodi der baad phir koshish karein.", voice="alice", language="hi-IN")
        return Response(str(resp), mimetype="text/xml")

    if not row:
        resp.say("Session details not found.", voice="alice", language="en-IN")
        return Response(str(resp), mimetype="text/xml")

    session_data = dict(row)
    medicines = json.loads(session_data["medicines_json"] or "[]")
    symptoms = json.loads(session_data["symptoms_json"] or "[]")
    detected_transcript = session_data["transcript"]

    # Resolution pipeline execution
    resolved_results = []
    low_confidence_items = []
    
    for med in medicines:
        confidence = (med.get("confidence") or "").lower()
        is_illegible = med.get("illegible", False)
        med_name = med.get("name") or med.get("raw_text") or "unknown"
        
        # Low confidence or illegible medicine handling
        if confidence == "low" or is_illegible:
            low_confidence_items.append(med_name)
            logger.info(f"Session {session_id}: Skipping low-confidence/illegible medicine '{med_name}'")
            continue

        # High or Medium confidence matching
        try:
            res = resolve_brand(med_name)
            match = res.get("match")
            
            if not match:
                resolved_results.append({
                    "input_name": med_name,
                    "matched": False,
                    "reason": "No match found in Indian Medicines database"
                })
                continue
                
            compositions = match.get("resolved_composition", [])
            composition_salts = [normalize_salt(c["salt"]) for c in compositions]
            
            # Lookup Jan Aushadhi generic equivalent
            ja_match = None
            if composition_salts:
                combined_salt = " + ".join(composition_salts)
                ja_match = lookup_jan_aushadhi(
                    salt_normalized=combined_salt,
                    strength=med.get("strength"),
                    form=med.get("form")
                )
                if not ja_match:
                    # Fallback to first individual salt
                    ja_match = lookup_jan_aushadhi(
                        salt_normalized=composition_salts[0],
                        strength=med.get("strength"),
                        form=med.get("form")
                    )

            # Lookup NPPA ceiling price
            nppa_match = None
            if composition_salts:
                combined_salt = " + ".join(composition_salts)
                nppa_match = lookup_nppa_price(
                    salt_normalized=combined_salt,
                    strength=med.get("strength"),
                    form=med.get("form")
                )
                if not nppa_match:
                    # Fallback to first individual salt
                    nppa_match = lookup_nppa_price(
                        salt_normalized=composition_salts[0],
                        strength=med.get("strength"),
                        form=med.get("form")
                    )

            # Lookup Nearest Kendra using provided pincode
            nearest_kendra = None
            if pincode:
                kendras = find_nearest_kendras(pincode, n=1)
                if kendras:
                    nearest_kendra = kendras[0]

            # Cost projection calculations
            branded_price = match.get("price_per_strip") or 0.0
            generic_price = ja_match.get("mrp_per_strip") if ja_match else 0.0
            units = match.get("units_per_strip") or 10
            doses = parse_doses_per_day(med.get("frequency"))
            days = parse_course_days(med.get("duration"))
            
            proj = calculate_cost_projection(
                branded_price_per_strip=branded_price,
                generic_price_per_strip=generic_price,
                units_per_strip=units,
                doses_per_day=doses,
                course_days=days
            )

            # Get BODHI symptom drug prescribing frequency check
            freq_data = None
            if composition_salts and symptoms:
                freq_data = get_symptom_drug_frequency(composition_salts, symptoms)

            resolved_data = {
                "input_name": med_name,
                "matched": True,
                "brand_name": match["brand_name"],
                "composition": ", ".join(composition_salts),
                "nppa": nppa_match,
                "jan_aushadhi": ja_match,
                "nearest_kendra": nearest_kendra,
                "projections": proj,
                "symptom_frequency": freq_data
            }
            resolved_results.append(resolved_data)

            # Log to SQLite resolution_log for auditing
            try:
                conn = get_db()
                conn.execute(
                    """INSERT INTO resolution_log (
                        session_id, input_name, matched_brand, composition, 
                        nppa_ceiling_price, ja_generic_name, ja_mrp, 
                        savings_course, nearest_kendra_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id, med_name, match["brand_name"], ", ".join(composition_salts),
                        nppa_match.get("ceiling_price_per_unit") if nppa_match else None,
                        ja_match.get("generic_name") if ja_match else None,
                        ja_match.get("mrp_per_strip") if ja_match else None,
                        proj["course"]["saving"],
                        nearest_kendra.get("name") if nearest_kendra else None
                    )
                )
                conn.commit()
                conn.close()
            except Exception as db_err:
                logger.error(f"Failed to log resolution audit: {db_err}")

        except Exception as e:
            logger.exception(f"Session {session_id}: Error resolving medicine '{med_name}': {e}")

    # Build Response Text Block
    response_blocks = []
    
    # 1. Headline summary
    response_blocks.append("Humne aapki aawaz se prescription ka vivaran taiyar kar liya hai.")
    response_blocks.append(f"Aapne bataya ki: {detected_transcript}.")

    # 2. Detail each resolved medicine
    for res in resolved_results:
        med_in = res["input_name"]
        if not res["matched"]:
            response_blocks.append(f"Dawa {med_in} ke liye database me match nahi mila.")
            continue
            
        comp = res["composition"]
        response_blocks.append(f"Dawa {res['brand_name']} ka composition {comp} hai.")
        
        # NPPA
        nppa = res["nppa"]
        if nppa:
            ceil = nppa["ceiling_price_per_unit"]
            response_blocks.append(f"NPPA sarkari ceiling price {ceil} rupay prati unit hai.")
        else:
            response_blocks.append("Is dawa ke liye NPPA ceiling price listed nahi hai.")

        # Jan Aushadhi MRP & Cost Projections
        ja = res["jan_aushadhi"]
        if ja:
            savings = res["projections"]["course"]["saving"]
            humanized_sav = humanize_saving(savings)
            response_blocks.append(
                f"Jan Aushadhi generic equivalent {ja['generic_name']} available hai. "
                f"Isse aapko pure course me {savings} rupay ki bachat hogi, jo ki {humanized_sav} ke barabar hai."
            )
        else:
            response_blocks.append(f"Dawa {med_in} ke liye koi Jan Aushadhi generic listed nahi mila.")

        # BODHI symptom frequency details
        freq = res["symptom_frequency"]
        if freq:
            response_blocks.append(
                f"Sarkari records ke anusar, yeh dawa {freq['symptom_cluster']} ke upchar me "
                f"{freq['frequency_percent']} pratishat mamlo me di jati hai. "
                f"Kripya dhyan de ki nuskha doctor ke nirikshan par nirbhar karta hai. "
                f"Aap apne pharmacist se is dava ke vikalp ke bare me pooch sakte hain."
            )

        # Nearest Kendra Details
        kendra = res["nearest_kendra"]
        if kendra:
            response_blocks.append(
                f"Aapke pin code {pincode} ke paas, sabse nazdiki kendra {kendra['name']} "
                f"lagbhag {kendra['distance_km']} kilometer ki duri par hai."
            )

    # 3. Add allergy check warning (explaining limitations, not hiding it)
    response_blocks.append("Allergy checks need your saved profile in the app.")

    # 4. Add low confidence warning if any items skipped
    if low_confidence_items:
        items_str = ", ".join(low_confidence_items)
        response_blocks.append(
            f"Hum dawa {items_str} ko thik se nahi samajh sake. "
            f"Kripya is dawa ka naam dobara dhire bolkar koshish karein."
        )

    # 5. Mandated legal disclaimer
    disclaimer = (
        "This card presents public information only. It does not constitute medical advice "
        "or a recommendation to substitute any medicine. Always consult your doctor."
    )
    response_blocks.append(disclaimer)

    # Compile the final complete text block in one place
    final_response_text = " ".join(response_blocks)

    # Filter through banned phrases gate
    try:
        clean_text = compliance_check(final_response_text)
    except ValueError:
        # Compliance gate fail fallback
        clean_text = (
            "Hum aapki prescription ka vivaran taiyar nahi kar sake. Kripya app me check kijiye. "
            "This card presents public information only. It does not constitute medical advice."
        )

    # Synthesize audio with ElevenLabs
    try:
        audio_bytes = generate_tts(clean_text)
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO voice_audio_cache (call_sid, audio_data, created_at)
                VALUES (?, ?, datetime('now'))
            """, (session_id, sqlite3.Binary(audio_bytes)))
            conn.commit()
            conn.close()
        except Exception as db_err:
            logger.error(f"Failed to cache voice audio: {db_err}")
        resp.play(f"/serve-audio?session={session_id}")
    except Exception as e:
        logger.exception(f"Session {session_id}: ElevenLabs TTS synthesis failed: {e}")
        # Twilio standard fallback using text-to-speech
        resp.say(clean_text, voice="alice", language="hi-IN")

    return Response(str(resp), mimetype="text/xml")

# ── SERVE AUDIO CACHE ────────────────────────────────

@app.route("/serve-audio")
def serve_audio():
    """Serves the cached TTS audio bytes in-memory, then removes it from cache."""
    session_id = request.args.get("session", "default")
    audio = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT audio_data FROM voice_audio_cache WHERE call_sid = ?", (session_id,))
        row = cursor.fetchone()
        if row:
            audio = row["audio_data"]
            # Delete from cache
            cursor.execute("DELETE FROM voice_audio_cache WHERE call_sid = ?", (session_id,))
            # Clean up rows older than 1 hour
            cursor.execute("DELETE FROM voice_audio_cache WHERE created_at < datetime('now', '-1 hour')")
            conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to query/serve audio cache: {e}")
        audio = None

    if not audio:
        return "Audio not found or expired", 404
    return Response(io.BytesIO(audio).read(), mimetype="audio/mpeg")

if __name__ == "__main__":
    # Ensure DB tables are initialized
    from voice_channel.database import init_db
    init_db()
    
    port = int(os.getenv("PORT", 8001))
    logger.info(f"Starting PrescriptIQ Voice Intake Channel on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
