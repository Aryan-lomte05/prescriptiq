# voice_channel/test_voice_app.py
import sys
import json
import uuid
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path

# Path configuration
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
sys.path.append(str(PROJECT_ROOT))

# Set dummy env vars for testing before importing app
import os
os.environ["GEMINI_API_KEY"] = "mock_gemini_key"
os.environ["TWILIO_ACCOUNT_SID"] = "mock_sid"
os.environ["TWILIO_AUTH_TOKEN"] = "mock_token"
os.environ["TWILIO_PHONE_NUMBER"] = "+15555555555"
os.environ["ELEVENLABS_API_KEY"] = "mock_eleven_key"
os.environ["BASE_URL"] = "http://localhost:8001"

from voice_channel.voice_app import app, BANNED_PHRASES, compliance_check, get_db

class TestVoiceApp(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        # Initialize DB schemas
        from voice_channel.database import init_db
        init_db()
        conn = get_db()
        conn.execute("DELETE FROM call_sessions")
        conn.execute("DELETE FROM resolution_log")
        conn.commit()
        conn.close()

    def test_voice_entry(self):
        print("--- Testing /voice Entry Endpoint ---")
        response = self.client.post("/voice")
        self.assertEqual(response.status_code, 200)
        xml_data = response.data.decode("utf-8")
        self.assertIn("<Record", xml_data)
        self.assertIn("PrescriptIQ", xml_data)
        print("/voice Entry: PASS")

    def test_compliance_check(self):
        print("--- Testing Compliance Filter Gate ---")
        # Safe text
        safe = "This medicine is Augmentin 625mg. Total savings: 104 rupees. Always consult your doctor."
        self.assertEqual(compliance_check(safe), safe)
        
        # Banned phrases should raise ValueError
        for phrase in BANNED_PHRASES:
            banned_text = f"This medicine is {phrase} and you should consult a doctor."
            with self.assertRaises(ValueError):
                compliance_check(banned_text)
        print("Compliance Gate: PASS")

    @patch("voice_channel.voice_app.client.models.generate_content")
    @patch("requests.get")
    def test_handle_recording(self, mock_requests_get, mock_gemini_generate):
        print("--- Testing /handle-recording Webhook ---")
        # Mock Twilio audio download
        mock_response = MagicMock()
        mock_response.content = b"fake_wav_audio_bytes"
        mock_requests_get.return_value = mock_response

        # Mock Gemini structured JSON response
        mock_gemini_response = MagicMock()
        mock_gemini_response.text = json.dumps({
            "transcript": "mujhe bukhar hai aur doctor ne augmentin likhi hai",
            "transcript_en": "I have fever and doctor prescribed augmentin",
            "medicines": [{
                "name": "Augmentin 625",
                "strength": "625mg",
                "form": "tablet",
                "frequency": "1-0-1",
                "duration": "5 days",
                "confidence": "high",
                "illegible": False,
                "raw_text": None
            }],
            "symptoms": ["fever"],
            "duration_mentioned": "5 days",
            "severity_mentioned": "moderate",
            "body_parts_mentioned": [],
            "overall_confidence": "high"
        })
        mock_gemini_generate.return_value = mock_gemini_response

        session_id = str(uuid.uuid4()) if 'uuid' in globals() else "test-session-123"
        response = self.client.post(
            f"/handle-recording?session={session_id}",
            data={"RecordingUrl": "http://twilio.com/recording", "From": "+1234567890"}
        )
        self.assertEqual(response.status_code, 200)
        xml_data = response.data.decode("utf-8")
        self.assertIn("<Gather", xml_data)
        self.assertIn("pin code", xml_data)

        # Check call_sessions db entry
        conn = get_db()
        row = conn.execute("SELECT * FROM call_sessions WHERE session_id = ?", (session_id,)).fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["caller_phone"], "+1234567890")
        print("/handle-recording execution: PASS")

    @patch("voice_channel.voice_app.generate_tts")
    def test_handle_pincode_and_resolution(self, mock_generate_tts):
        print("--- Testing /handle-pincode & Full Resolution Pipeline ---")
        mock_generate_tts.return_value = b"fake_mp3_bytes"
        session_id = "test-session-456"
        
        # Manually seed session data
        conn = get_db()
        conn.execute(
            """INSERT INTO call_sessions (
                session_id, caller_phone, transcript, transcript_en, 
                overall_confidence, symptoms_json, duration_mentioned, 
                severity_mentioned, body_parts_mentioned_json, medicines_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id, "+1234567890", "mujhe bukhar hai aur augmentin chahiye", 
                "I have fever and need augmentin", "high", json.dumps(["fever"]), 
                "5 days", "moderate", json.dumps([]), json.dumps([{
                    "name": "Augmentin 625",
                    "strength": "625mg",
                    "form": "tablet",
                    "frequency": "1-0-1",
                    "duration": "5 days",
                    "confidence": "high",
                    "illegible": False,
                    "raw_text": None
                }])
            )
        )
        conn.commit()
        conn.close()

        # Submit valid Pune pincode 411001
        response = self.client.post(
            f"/handle-pincode?session={session_id}",
            data={"Digits": "411001"}
        )
        self.assertEqual(response.status_code, 200)
        xml_data = response.data.decode("utf-8")
        self.assertIn("<Play", xml_data)
        self.assertIn("/serve-audio", xml_data)

        # Check resolution log db entry
        conn = get_db()
        log_row = conn.execute("SELECT * FROM resolution_log WHERE session_id = ?", (session_id,)).fetchone()
        conn.close()
        self.assertIsNotNone(log_row)
        self.assertEqual(log_row["input_name"], "Augmentin 625")
        self.assertIsNotNone(log_row["ja_generic_name"])
        print("/handle-pincode resolution & output: PASS")

    @patch("voice_channel.voice_app.generate_tts")
    def test_handle_pincode_low_confidence_and_compliance_fallback(self, mock_generate_tts):
        print("--- Testing Low-Confidence Skipping & Compliance Fallback ---")
        mock_generate_tts.return_value = b"fake_mp3_bytes"
        
        # 1. Test low confidence skipping
        session_id_low = "test-session-low"
        conn = get_db()
        conn.execute(
            """INSERT INTO call_sessions (
                session_id, caller_phone, transcript, transcript_en, 
                overall_confidence, symptoms_json, duration_mentioned, 
                severity_mentioned, body_parts_mentioned_json, medicines_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id_low, "+1234567890", "mujhe ek dhundli dawa chahiye", 
                "I need some blurry medicine", "low", json.dumps([]), 
                None, None, json.dumps([]), json.dumps([{
                    "name": "DawaX",
                    "strength": None,
                    "form": None,
                    "frequency": None,
                    "duration": None,
                    "confidence": "low",
                    "illegible": True,
                    "raw_text": "DawaX"
                }])
            )
        )
        conn.commit()
        conn.close()

        response = self.client.post(
            f"/handle-pincode?session={session_id_low}",
            data={"Digits": "411001"}
        )
        self.assertEqual(response.status_code, 200)
        
        # Verify that no resolution log is created for low confidence skipped items
        conn = get_db()
        log_row = conn.execute("SELECT * FROM resolution_log WHERE session_id = ?", (session_id_low,)).fetchone()
        conn.close()
        self.assertIsNone(log_row)
        print("Low-confidence skipping: PASS")

        # 2. Test compliance gate failure fallback
        session_id_banned = "test-session-banned"
        conn = get_db()
        conn.execute(
            """INSERT INTO call_sessions (
                session_id, caller_phone, transcript, transcript_en, 
                overall_confidence, symptoms_json, duration_mentioned, 
                severity_mentioned, body_parts_mentioned_json, medicines_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id_banned, "+1234567890", "wrong input here", 
                "wrong input here", "high", json.dumps([]), 
                None, None, json.dumps([]), json.dumps([])
            )
        )
        conn.commit()
        conn.close()

        # Digits submit
        response = self.client.post(
            f"/handle-pincode?session={session_id_banned}",
            data={"Digits": "411001"}
        )
        self.assertEqual(response.status_code, 200)
        # Verify TTS mock was called with clean fallback text
        # The fallback text must be: "Hum aapki prescription ka vivaran taiyar nahi kar sake. Kripya app me check kijiye. This card presents public information only. It does not constitute medical advice."
        called_args = mock_generate_tts.call_args[0][0]
        self.assertIn("Hum aapki prescription ka vivaran taiyar nahi kar sake", called_args)
        print("Compliance gate fallback: PASS")

if __name__ == "__main__":
    unittest.main()
