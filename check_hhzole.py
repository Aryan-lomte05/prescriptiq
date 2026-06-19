import json
with open('backend/data/medicines.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

if isinstance(data, dict):
    medicines = data.get('medicines', [])
elif isinstance(data, list):
    medicines = data
else:
    medicines = []

matches = []
for m in medicines:
    if isinstance(m, dict):
        bname = m.get('brand_name', '')
        if 'hhzole' in bname.lower() or 'hitrazole' in bname.lower() or 'hh zole' in bname.lower() or 'itraconazole' in bname.lower():
            matches.append(m)

print(f'Found {len(matches)} matches:')
for m in matches[:50]:
    bname = m.get('brand_name', '')
    if 'hh' in bname.lower() or 'hit' in bname.lower():
        print(f"- {bname}")
