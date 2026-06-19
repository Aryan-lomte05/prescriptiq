import json
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

print("===========================================")
print("ACUTE PRESCRIPTION TEST: Paracetamol + Azithromycin + Cetirizine")
print("===========================================\n")

payload = {
    "medicines": [
        {
            "name": "Calpol",
            "display_name": "Calpol 500",
            "strength": "500",
            "strength_value": "500",
            "strength_unit": "mg",
            "form": "tablet",
            "frequency": "TDS",
            "duration": "5 days",
            "confidence": "high"
        },
        {
            "name": "Azithral",
            "display_name": "Azithral 500",
            "strength": "500",
            "strength_value": "500",
            "strength_unit": "mg",
            "form": "tablet",
            "frequency": "OD",
            "duration": "5 days",
            "confidence": "high"
        },
        {
            "name": "Cetzip",
            "display_name": "Cetzip 10",
            "strength": "10",
            "strength_value": "10",
            "strength_unit": "mg",
            "form": "tablet",
            "frequency": "HS",
            "duration": "5 days",
            "confidence": "high"
        }
    ],
    "symptoms": ["fever", "throat pain", "runny nose"]
}

response = client.post("/api/resolve", json=payload)
data = response.json()

results = data.get("results", [])

for r in results:
    print(f"Medicine: {r['input_name']}")
    
    comp = r.get("composition", [])
    salt_str = " + ".join([c["salt"] for c in comp]) if comp else "Unknown"
    print(f"  Composition: {salt_str}")
    
    ja = r.get("jan_aushadhi", {})
    if ja.get("found"):
        print(f"  Jan Aushadhi: Found! {ja.get('generic_name')} - Rs {ja.get('mrp_per_strip')}/strip")
    else:
        print("  Jan Aushadhi: No generic equivalent listed.")
        
    symptom_freq = r.get("symptom_frequency")
    if symptom_freq:
        print(f"  BODHI Symptom Match: {symptom_freq.get('frequency_percent', 0)}% of patients with these symptoms are prescribed this salt.")
    
    proj = r.get("cost_projection")
    if proj:
        if proj.get("projection_available", True):
            print(f"  Cost Projection: Branded (Rs {proj['course']['branded']}) vs Generic (Rs {proj['course']['generic']}) for the course. Savings: Rs {proj['course']['saving']}")
        else:
            print(f"  Cost Projection: {proj.get('message', 'Not available')}")
    print("")

print("===========================================")
print("ACUTE TEST COMPLETE")
print("===========================================")
