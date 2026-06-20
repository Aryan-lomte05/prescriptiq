import sys, base64, httpx, json

IMAGE = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\c1415883-4d77-4ce4-b73d-b1d6f1213b6e\media__1781927456689.jpg"

with open(IMAGE, "rb") as f:
    b64 = base64.b64encode(f.read()).decode()

print("Sending to /api/ocr ...")
r = httpx.post("http://localhost:8000/api/ocr",
    json={"image_base64": b64, "prescription_type": "handwritten"},
    timeout=90)

print(f"Status: {r.status_code}")
if r.status_code == 200:
    d = r.json()
    print(f"Confidence: {d.get('overall_confidence')}  Model: {d.get('model_used')}")
    print(f"Medicines ({len(d.get('medicines',[]))}):")
    for m in d.get("medicines", []):
        print(f"  - {m.get('name')} {m.get('strength') or ''} | {m.get('form') or ''} | {m.get('frequency') or ''} | conf={m.get('confidence')}")
    tests = d.get("diagnostic_tests", [])
    if tests:
        print(f"Diagnostics ({len(tests)}):")
        for t in tests:
            print(f"  - {t.get('name')} conf={t.get('confidence')}")
else:
    print(r.text[:500])

print()
print("Sending to /api/resolve ...")
meds = [{"name": m.get("name"), "strength": m.get("strength"), "form": m.get("form")}
        for m in d.get("medicines", [])] if r.status_code == 200 else []
if meds:
    r2 = httpx.post("http://localhost:8000/api/resolve",
        json={"medicines": meds}, timeout=30)
    if r2.status_code == 200:
        d2 = r2.json()
        for m in d2.get("medicines", []):
            ja = m.get("jan_aushadhi") or {}
            print(f"  {m.get('name')} -> {m.get('resolution_state')} | salt={m.get('composition_str','?')} | JA={ja.get('generic_name','N/A')} ₹{ja.get('mrp_per_strip','?')}")
    else:
        print(f"Resolve error: {r2.status_code} {r2.text[:300]}")
