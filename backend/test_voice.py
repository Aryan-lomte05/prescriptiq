import base64
import requests
import json
import sys
import os

try:
    from gtts import gTTS
except ImportError:
    print("Please install gTTS: pip install gTTS")
    sys.exit(1)

audio_path = "test_audio.mp3"

print("Generating test audio...")
tts = gTTS(
    text="Augmentin 625 twice daily for five days. Paracetamol five hundred thrice daily for three days. Pantoprazole forty milligrams once daily for ten days.",
    lang='en'
)
tts.save(audio_path)

try:
    with open(audio_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
except Exception as e:
    print(f"Error reading audio: {e}")
    sys.exit(1)

payload = {
    "audio_base64": b64,
    "language": "en"
}

print("Sending audio to PrescriptIQ Voice API (/api/voice/prescribe)...")
try:
    response = requests.post("http://localhost:8000/api/voice/prescribe", json=payload)
    print("\n=== VOICE PRESCRIBE RESPONSE ===")
    print(json.dumps(response.json(), indent=2))
except Exception as e:
    print(f"\nRequest failed: {e}")

# Clean up
if os.path.exists(audio_path):
    os.remove(audio_path)
