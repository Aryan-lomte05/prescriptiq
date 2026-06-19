import requests
import json

print("Running Test 3: Allergy Overlap Alert")
payload = {
    "medicines": [{"name": "Augmentin 625", "strength": "625mg",
                   "form": "tablet", "frequency": "BD",
                   "duration": "5 days", "confidence": "high", "illegible": False}],
    "symptoms": ["throat pain"],
    "allergy_profile": ["penicillin", "amoxicillin"],  # should match Amoxicillin composition
    "patient_pincode": "400028"
}
resp = requests.post("http://localhost:8000/api/resolve", json=payload).json()
try:
    r = resp["results"][0]
    alerts = r.get("allergy_alerts", [])
    print(f"Alerts Found: {len(alerts)}")
    if alerts:
        print(json.dumps(alerts, indent=2))
except Exception as e:
    print("Failed to parse response:", resp)
