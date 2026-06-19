"""
Ingest A-Z Medicines Dataset of India (Kaggle, 253973 entries)
into PrescriptIQ's medicines.json format.

CSV columns used:
  name               -> brand_name
  short_composition1 -> composition[0] (salt + strength)
  short_composition2 -> composition[1] (salt + strength, if present)
  price(Rs)          -> price_inr
  manufacturer_name  -> manufacturer
  pack_size_label    -> pack_size
  type               -> type (allopathy / ayurvedic / etc.)
  Is_discontinued    -> is_discontinued (filter these out)
"""
import pandas as pd
import json
import re
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

CSV_PATH = "C:/Users/Aryan/Downloads/archive (4)/A_Z_medicines_dataset_of_India.csv"
OUT_PATH = "e:/Hackathons/PrescriptIQ/backend/data/medicines.json"

SALT_RE = re.compile(r'^(.+?)\s*\(([\d.]+\s*\w+)\)\s*$')

def parse_salt(raw):
    """Parse 'Amoxycillin  (500mg) ' -> {'salt': 'amoxycillin', 'strength': '500mg'}"""
    if not raw or str(raw).strip() in ('', 'nan'):
        return None
    raw = str(raw).strip()
    m = SALT_RE.match(raw)
    if m:
        return {
            'salt': m.group(1).strip().lower(),
            'strength': m.group(2).strip().lower()
        }
    return {'salt': raw.lower(), 'strength': ''}


print("Reading CSV...")
df = pd.read_csv(CSV_PATH, encoding='utf-8', low_memory=False)
print(f"Total rows: {len(df)}")

# Filter out discontinued
active = df[df['Is_discontinued'] == False].copy()
print(f"Active (non-discontinued): {len(active)}")

# Also filter allopathy only for brand DB (keep all for validation purposes)
allopathy = active[active['type'].str.lower().str.strip() == 'allopathy'].copy()
print(f"Allopathy only: {len(allopathy)}")

medicines = []
for _, row in allopathy.iterrows():
    name = str(row.get('name', '')).strip()
    if not name or name == 'nan':
        continue

    composition = []
    s1 = parse_salt(row.get('short_composition1', ''))
    s2 = parse_salt(row.get('short_composition2', ''))
    if s1:
        composition.append(s1)
    if s2:
        composition.append(s2)

    # Derive a normalized brand name (strip dosage suffix for index)
    brand_norm = re.sub(
        r'\s+\d+\.?\d*\s*(mg|mcg|ml|g|iu|%)?|\s+(tablet|capsule|syrup|injection|drops|cream|gel|ointment|suspension|solution)s?\b',
        '', name, flags=re.IGNORECASE
    ).strip().lower()

    price_raw = row.get('price(\u20b9)', None)
    try:
        price_inr = float(price_raw) if price_raw and str(price_raw) != 'nan' else None
    except Exception:
        price_inr = None

    medicines.append({
        'brand_name':      name,
        'brand_normalized': brand_norm,
        'composition':     composition,
        'composition_str': ' + '.join(f"{c['salt']} {c['strength']}".strip() for c in composition),
        'price_inr':       price_inr,
        'manufacturer':    str(row.get('manufacturer_name', '')).strip(),
        'pack_size':       str(row.get('pack_size_label', '')).strip(),
        'type':            'allopathy',
        'is_discontinued': False
    })

print(f"Parsed {len(medicines)} medicines")

# Write output
out = {'medicines': medicines, '_source': 'A-Z Medicines Dataset of India (Kaggle, 1mg)', '_count': len(medicines)}
with open(OUT_PATH, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=None, separators=(',', ':'))

print(f"Written to {OUT_PATH}")
print(f"File size: {__import__('os').path.getsize(OUT_PATH) / 1024 / 1024:.1f} MB")
print()
print("Sample entries:")
for m in medicines[:3]:
    print(f"  {m['brand_name']} | {m['composition_str']} | {m['price_inr']}")
