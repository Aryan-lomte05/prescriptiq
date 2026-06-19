import base64, requests, os

print("Running Test 4: Hindi Voice Prescription")

try:
    from gtts import gTTS
    tts = gTTS(text="Paracetamol paanch sau, din mein teen baar, paanch din ke liye.", lang='hi')
    tts.save("hindi_rx.mp3")
    with open("hindi_rx.mp3", "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    os.remove("hindi_rx.mp3")

    resp = requests.post("http://localhost:8000/api/voice/prescribe",
        json={"audio_base64": b64, "language": "hi"}).json()
    import json
    print(json.dumps(resp, indent=2))
except Exception as e:
    print("Test failed:", str(e))
