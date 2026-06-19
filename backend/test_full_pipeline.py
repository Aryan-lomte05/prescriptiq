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

def generate_audio_b64(text, filename):
    print(f"Bypassing audio generation for: '{text}'...")
    return "fake_base64_audio"
    # filename = os.path.join(temp_dir, filename)
    # tts = gTTS(text=text, lang="en", tld="co.in")
    # tts.save(filename)
    # with open(filename, "rb") as f:
    #     b64 = base64.b64encode(f.read()).decode("utf-8")
    # os.remove(filename)
    # return b64

BASE_URL = "http://localhost:8000"

print("===========================================")
print("STEP 1: SYMPTOM INTAKE (Voice)")
print("===========================================")
symptom_text = "Doctor, I have been feeling very weak lately. My legs are aching and I have a tingling numbness in my feet for the past month."
symptom_b64 = generate_audio_b64(symptom_text, "symptom.mp3")

symptom_resp = requests.post(f"{BASE_URL}/api/voice", json={"audio_base64": symptom_b64, "language": "en"}).json()
print("Extracted Symptoms:", symptom_resp.get("symptoms"))

print("\n===========================================")
print("STEP 2: PRESCRIPTION INTAKE (Voice Dictation)")
print("===========================================")
rx_text = "Tab D3 KIND 60K once a week. Tab NERVITOP once daily."
rx_b64 = generate_audio_b64(rx_text, "rx.mp3")

rx_resp = requests.post(f"{BASE_URL}/api/voice/prescribe", json={"audio_base64": rx_b64, "language": "en"}).json()
medicines = rx_resp.get("medicines", [])
print("Extracted Medicines:")
for m in medicines:
    print(f"  - {m.get('display_name', m['name'])} ({m.get('frequency', '')})")

print("\n===========================================")
print("STEP 3 & 4: TRANSPARENCY CARD GENERATION (Resolver)")
print("===========================================")
resolve_payload = {
    "medicines": medicines,
    "symptoms": symptom_resp.get("symptoms", []),
    "allergy_profile": [],
    "patient_pincode": "400028"
}

resolve_resp = requests.post(f"{BASE_URL}/api/resolve", json=resolve_payload).json()
results = resolve_resp.get("results", [])

for r in results:
    print(f"\nMedicine: {r['input_name']}")
    
    # Generic & NPPA
    comp = r.get("composition", [])
    salt_str = " + ".join([c["salt"] for c in comp]) if comp else "Unknown"
    print(f"  Composition: {salt_str}")
    
    ja = r.get("jan_aushadhi", {})
    if ja.get("found"):
        print(f"  Jan Aushadhi: Found! {ja.get('generic_name')} - Rs {ja.get('mrp_per_strip')}/strip")
    else:
        print("  Jan Aushadhi: No generic equivalent listed.")
        
    nppa = r.get("nppa", {})
    if nppa.get("found"):
        print(f"  NPPA Ceiling Price: Rs {nppa.get('ceiling_price_per_unit')}/unit")
        
    symptom_freq = r.get("symptom_frequency")
    if symptom_freq:
        print(f"  BODHI Symptom Match: {symptom_freq.get('frequency_percent', 0)}% of patients with these symptoms are prescribed this salt.")
    
    proj = r.get("cost_projection")
    if proj:
        print(f"  Cost Projection: Branded (Rs {proj['monthly']['branded']}) vs Generic (Rs {proj['monthly']['generic']}) per month. Savings: Rs {proj['monthly']['saving']}")

print("\n===========================================")
print("PIPELINE TEST COMPLETE")
print("===========================================")
