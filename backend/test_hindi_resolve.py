import requests
import json

print("Running Test: Hindi voice -> resolver end to end")
payload = {
    "medicines": [{"name": "पारसीटमॉल", "strength": "500mg", "form": "unknown",
                   "frequency": "TDS", "duration": "5 days",
                   "confidence": "high", "illegible": False,
                   "display_name": "Paracetamol 500mg",  # from transcript_en
                   "name_for_matching": "Paracetamol"}],  # add this field
    "symptoms": ["fever"], "allergy_profile": [], "patient_pincode": "400028"
}
resp = requests.post("http://localhost:8000/api/resolve", json=payload).json()
try:
    print(json.dumps(resp, indent=2))
except Exception as e:
    print("Failed to print response:", resp)
