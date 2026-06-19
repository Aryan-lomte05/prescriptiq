import requests

print("Running Test 2: Unmatched Medicine")
payload = {
    "medicines": [{"name": "Zylofrix 200", "strength": "200mg",
                   "form": "tablet", "frequency": "BD",
                   "duration": "5 days", "confidence": "high", "illegible": False}],
    "symptoms": ["fever"],
    "allergy_profile": [],
    "patient_pincode": "400028"
}
resp = requests.post("http://localhost:8000/api/resolve", json=payload).json()
try:
    r = resp["results"][0]
    bm = r.get("brand_match", {})
    print(f"Brand Match Found: {bm.get('match_found')}")
    print(f"Match Message: {bm.get('message')}")
    print(f"Composition: {r.get('composition')}")
except Exception as e:
    print("Failed to parse response:", resp)
