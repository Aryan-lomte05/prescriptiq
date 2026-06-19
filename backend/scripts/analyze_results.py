import json
from collections import Counter

data = json.load(open(r'e:\Hackathons\PrescriptIQ\backend\batch_eval_results.json', encoding='utf-8'))
results = data['results']
stats = data['stats']

# Failure breakdown
ocr_422 = [r for r in results if 'OCR_FAILED(422' in (r.get('error') or '')]
ocr_503 = [r for r in results if 'OCR_FAILED(503' in (r.get('error') or '')]
resolve_500 = [r for r in results if 'RESOLVE_FAILED(500' in (r.get('error') or '')]
ok = [r for r in results if r.get('resolve')]

print("=" * 60)
print("BATCH EVAL RESULTS -- DEEP ANALYSIS")
print("=" * 60)
print(f"Total:              {len(results)}")
print(f"Fully OK:           {len(ok)}")
print(f"OCR 422 (corrupt):  {len(ocr_422)}")
print(f"OCR 503 (rate lim): {len(ocr_503)}")
print(f"Resolve 500:        {len(resolve_500)}")
print()

# Useful OCR success (excluding 503s which are infrastructure, not content)
usable = 129 - len(ocr_503)
print(f"Usable images (excl 503): {usable}")
print(f"OCR success of usable:    {stats['ocr_success']}/{usable} ({100*stats['ocr_success']//usable}%)")
print(f"Brand match rate:         {stats['total_matched_to_database']}/{stats['total_medicines_extracted']} medicines ({100*stats['total_matched_to_database']//max(stats['total_medicines_extracted'],1)}%)")
print(f"Jan Aushadhi rate:        {stats['total_jan_aushadhi_found']}/{stats['total_medicines_extracted']} medicines ({100*stats['total_jan_aushadhi_found']//max(stats['total_medicines_extracted'],1)}%)")
print(f"NPPA rate:                {stats['total_nppa_found']}/{stats['total_medicines_extracted']} medicines ({100*stats['total_nppa_found']//max(stats['total_medicines_extracted'],1)}%)")
print()

# Top savings
print("TOP 5 PRESCRIPTIONS BY SAVINGS:")
top = sorted(results, key=lambda r: r.get('savings_inr', 0), reverse=True)[:5]
for r in top:
    meds = ', '.join(m['name'] for m in r.get('medicines_extracted', [])[:3])
    print(f"  {r['image']:12s}  Rs.{r['savings_inr']:6.0f}  [{meds}]")
print()

# Confidence distribution
print("OCR CONFIDENCE DISTRIBUTION:")
print(f"  High:   {stats['confidence_high']} ({100*stats['confidence_high']//max(stats['ocr_success'],1)}%)")
print(f"  Medium: {stats['confidence_medium']} ({100*stats['confidence_medium']//max(stats['ocr_success'],1)}%)")
print(f"  Low:    {stats['confidence_low']} ({100*stats['confidence_low']//max(stats['ocr_success'],1)}%)")
print()

# Medicines per prescription
med_counts = [len(r.get('medicines_extracted', [])) for r in ok]
if med_counts:
    print(f"MEDICINES PER PRESCRIPTION:")
    print(f"  Avg:  {sum(med_counts)/len(med_counts):.1f}")
    print(f"  Max:  {max(med_counts)}")
    print(f"  Min:  {min(med_counts)}")
print()

# Unmatched drug names (the gap we need to fix)
unmatched_names = []
for r in ok:
    res = r.get('resolve') or {}
    all_meds = r.get('medicines_extracted', [])
    matched = res.get('brand_matched', 0)
    if matched < len(all_meds):
        for m in all_meds:
            unmatched_names.append(m['name'])

print(f"TOP 20 UNMATCHED DRUG NAMES (total {len(unmatched_names)} unmatched):")
top_unmatched = Counter(unmatched_names).most_common(20)
for name, count in top_unmatched:
    print(f"  {count}x  {name}")

print()
print("DIAGNOSTICS FOUND:")
all_tests = []
for r in results:
    all_tests.extend(r.get('diagnostic_tests', []) or [])
test_counter = Counter(t for t in all_tests if t)
for test, count in test_counter.most_common(10):
    print(f"  {count}x  {test}")
