import sys
sys.path.insert(0, ".")
from lib.resolver import rejoin_ocr_fragments, resolve_brand, _build_medicine_name_index

normalized_names, _, _ = _build_medicine_name_index()

print("--- Fragment Rejoin ---")
for t in ["CR Ocien", "CR Ocien tablet", "Am oxicillin", "Augmen tin", "Pan D"]:
    r = rejoin_ocr_fragments(t, normalized_names)
    tag = "REJOINED" if r != t else "unchanged"
    print(f"  [{tag}] {repr(t)} -> {repr(r)}")

print()
print("--- resolve_brand('CR Ocien') ---")
res = resolve_brand("CR Ocien")
print(f"  method:     {res['method']}")
print(f"  state:      {res['resolution_state']}")
print(f"  confidence: {res['confidence']}")
m = res.get("match") or {}
print(f"  brand:      {m.get('brand_name', 'NOT FOUND')}")
comp = m.get("composition", [])
if comp:
    print(f"  salt:       {comp[0].get('salt','')} {comp[0].get('strength','')}")
