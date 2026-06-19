from lib.diagnostics import lookup_multiple_tests
tests = ['CBC', 'HbA1c', 'LFT', 'Vitamin D3', 'TSH', 'Serum Creatinine', 'HRCT Chest', 'ECG', 'random gibberish xyz']
results = lookup_multiple_tests(tests)
for r in results:
    n = r.get("name", r.get("input_name", ""))
    if r['found']:
        print("FOUND", n, "CGHS:", r.get("cghs_ceiling_rate"), r.get("category"), "score:", r.get("match_score"))
    else:
        print("MISS ", n)
