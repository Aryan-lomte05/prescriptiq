"""
Full Resolution Report
======================
Takes every medicine name extracted by BOTH Groq and Qwen OCR runs,
runs each through the 246k-entry resolver, finds Jan Aushadhi generic,
and produces a per-image, per-medicine resolution table.

Sources:
  Groq results  -> ocr_text_results.json  (129 images, up to img 129)
  Qwen results  -> qwen_results.json      (76 images)
"""
import sys, os, json, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.append("e:/Hackathons/PrescriptIQ/backend")

GROQ_JSON   = "e:/Hackathons/PrescriptIQ/backend/ocr_text_results.json"
QWEN_JSON   = "e:/Hackathons/PrescriptIQ/backend/qwen_results.json"
ARTIFACT    = "C:/Users/Aryan/.gemini/antigravity-ide/brain/ce206c90-73af-459b-815a-8f32bcd704d2"
OUT_REPORT  = ARTIFACT + "/resolution_report.md"
OUT_JSON    = "e:/Hackathons/PrescriptIQ/backend/resolution_results.json"

# ── Load resolver + Jan Aushadhi ────────────────────────────────────────────
print("Loading resolver (246k medicines)...")
from lib.resolver import resolve_brand, _load_jan_aushadhi_db
from rapidfuzz import fuzz

ja_db = _load_jan_aushadhi_db()
print(f"  Loaded {len(ja_db)} Jan Aushadhi entries")

def find_ja_match(composition_str: str) -> dict | None:
    """Find the best Jan Aushadhi generic for a given composition string."""
    if not composition_str or not ja_db:
        return None
    best_score = 0
    best = None
    for entry in ja_db:
        ja_salt = (entry.get("salt_normalized") or entry.get("salt_name", "")).lower()
        if not ja_salt:
            continue
        score = fuzz.token_sort_ratio(composition_str.lower(), ja_salt)
        if score > best_score:
            best_score = score
            best = entry
    if best_score >= 70:
        return {**best, "_score": best_score}
    return None

# ── Load OCR results ─────────────────────────────────────────────────────────
groq_map, qwen_map = {}, {}

if os.path.exists(GROQ_JSON):
    with open(GROQ_JSON, encoding="utf-8") as f:
        for r in json.load(f).get("results", []):
            groq_map[r["image"]] = r
    print(f"  Groq: {len(groq_map)} images")

if os.path.exists(QWEN_JSON):
    with open(QWEN_JSON, encoding="utf-8") as f:
        for r in json.load(f).get("results", []):
            qwen_map[r["image"]] = r
    print(f"  Qwen: {len(qwen_map)} images")

# ── Build resolution records ─────────────────────────────────────────────────
all_images = sorted(
    set(list(groq_map.keys()) + list(qwen_map.keys())),
    key=lambda x: int(os.path.splitext(x)[0]) if os.path.splitext(x)[0].isdigit() else 9999
)
print(f"\nResolving {len(all_images)} images...")

report_rows = []  # for JSON output

with open(OUT_REPORT, "w", encoding="utf-8") as f:
    f.write("# Full Resolution Report — All Extracted Medicines\n\n")
    f.write("> Every medicine extracted by Groq or Qwen, resolved against 246k Indian Drug DB + Jan Aushadhi.\n\n")
    f.write("---\n\n")

for img in all_images:
    groq_rec = groq_map.get(img, {})
    qwen_rec = qwen_map.get(img, {})

    # Collect all medicine names: groq_name | qwen_name (deduplicated per image)
    groq_meds = []
    if groq_rec.get("status") == "ok":
        for m in groq_rec.get("medicines", []):
            name = m.get("text", m.get("name", "")).split(" | ")[0].strip()
            if name:
                groq_meds.append({"name": name, "conf": m.get("confidence", "?"), "source": "groq"})

    qwen_meds = []
    if qwen_rec.get("qwen_status") == "ok":
        for m in qwen_rec.get("medicines", []):
            name = m.get("name", "").strip()
            if name:
                qwen_meds.append({"name": name, "conf": m.get("confidence", "?"), "source": "qwen"})

    if not groq_meds and not qwen_meds:
        continue

    raw_img  = ("/" + ARTIFACT + "/raw_"  + img).replace("\\", "/").replace("//", "/")
    prep_img = ("/" + ARTIFACT + "/prep_" + img).replace("\\", "/").replace("//", "/")

    block = []
    block.append(f"## {img}\n")
    block.append("| Raw Photo | Preprocessed Photo |")
    block.append("|-----------|--------------------|")
    block.append(f"| ![{img}]({raw_img}) | ![{img}]({prep_img}) |\n")

    image_rows = []

    # Resolve all unique names (groq first, then qwen-only)
    seen = set()
    all_meds = groq_meds + [m for m in qwen_meds if m["name"].lower() not in {g["name"].lower() for g in groq_meds}]

    for med in all_meds:
        raw_name = med["name"]
        source   = med["source"]
        ocr_conf = med["conf"]

        if raw_name.lower() in seen:
            continue
        seen.add(raw_name.lower())

        # ── Resolve ────────────────────────────────────────────────────────
        res = resolve_brand(raw_name)
        match      = res.get("match")
        method     = res.get("method", "unmatched")
        score      = res.get("score", 0.0)
        norm_input = res.get("normalized_input", raw_name.lower())

        if match:
            brand_name   = match.get("brand_name", match.get("name", "?"))
            comp_str     = match.get("composition_str", "")
            if not comp_str and match.get("composition"):
                comp = match["composition"]
                if isinstance(comp, list):
                    comp_str = " + ".join(
                        f"{c.get('salt','')} {c.get('strength','')}".strip()
                        for c in comp if isinstance(c, dict)
                    )
            price_inr = match.get("price_inr")
            price_str = f"Rs {price_inr:.0f}" if price_inr else "?"
        else:
            brand_name = "NOT FOUND"
            comp_str   = ""
            price_str  = "?"

        # ── Score badge ────────────────────────────────────────────────────
        method = res.get("method", "unmatched")
        score  = res.get("score", 0.0)

        # Three-tier display:
        #   Confirmed       — exact match or verified salt (non-fuzzy)
        #   Possible match  — fuzzy match that passed all hard gates (show for review)
        #   No safe match   — below threshold or no match found
        if method in ("exact", "salt_direct", "salt_synonym"):
            badge   = "✅"
            verdict = "Confirmed"
        elif method == "fuzzy" and score >= 0.92:
            badge   = "⚠️"
            verdict = "Possible match — verify (score high)"
        elif method == "fuzzy" and score >= 0.80:
            badge   = "⚠️"
            verdict = "Possible match — verify"
        else:
            badge   = "❌"
            verdict = "No safe match found"

        # ── Jan Aushadhi lookup ────────────────────────────────────────────
        ja = find_ja_match(comp_str) if comp_str else None
        if ja:
            ja_name  = ja.get("salt_normalized") or ja.get("salt_name", "?")
            ja_price = ja.get("price") or ja.get("mrp", "?")
            ja_str   = f"{ja_name} @ Rs {ja_price}"
        else:
            ja_str = "No JA equivalent"

        # ── Write row ──────────────────────────────────────────────────────
        src_icon = "🔵" if source == "groq" else "🟠"
        block.append(f"### {src_icon} `{raw_name}` *(OCR conf: {ocr_conf}, source: {source})*\n")
        block.append(f"| Field | Value |")
        block.append(f"|---|---|")
        block.append(f"| DB Match | {badge} **{brand_name}** *(method: {method}, score: {score:.2f})* — {verdict} |")
        block.append(f"| Composition | {comp_str or 'unknown'} |")
        block.append(f"| Retail Price | {price_str} |")
        block.append(f"| Jan Aushadhi Generic | {ja_str} |")
        block.append("")

        image_rows.append({
            "image": img, "raw_name": raw_name, "source": source,
            "ocr_confidence": ocr_conf,
            "resolved_brand": brand_name, "method": method,
            "score": round(score, 3), "verdict": verdict,
            "composition": comp_str, "retail_price": price_str,
            "jan_aushadhi": ja_str
        })

    block.append("---\n")
    report_rows.extend(image_rows)

    with open(OUT_REPORT, "a", encoding="utf-8") as f:
        f.write("\n".join(block))

    resolved = sum(1 for r in image_rows if r["verdict"] == "Confirmed")
    print(f"  {img}: {len(image_rows)} meds, {resolved} confirmed, {len(image_rows)-resolved} flagged")

# ── Summary table ────────────────────────────────────────────────────────────
total   = len(report_rows)
confirm   = sum(1 for r in report_rows if r["verdict"] == "Confirmed")
review_hi = sum(1 for r in report_rows if "score high" in r.get("verdict",""))
review_lo = sum(1 for r in report_rows if r.get("verdict") == "Possible match — verify")
no_match  = sum(1 for r in report_rows if r.get("verdict") == "No safe match found")
has_ja    = sum(1 for r in report_rows if "No JA" not in r["jan_aushadhi"])

with open(OUT_REPORT, "a", encoding="utf-8") as f:
    f.write(f"\n## Summary\n\n")
    f.write(f"| Metric | Count | % |\n|---|---|---|\n")
    f.write(f"| Total medicines extracted | {total} | 100% |\n")
    f.write(f"| ✅ Confirmed (exact / salt match) | {confirm} | {100*confirm//total if total else 0}% |\n")
    f.write(f"| ⚠️ Possible match — verify (fuzzy ≥0.92) | {review_hi} | {100*review_hi//total if total else 0}% |\n")
    f.write(f"| ⚠️ Possible match — verify (fuzzy 0.80–0.91) | {review_lo} | {100*review_lo//total if total else 0}% |\n")
    f.write(f"| ❌ No safe match found | {no_match} | {100*no_match//total if total else 0}% |\n")
    f.write(f"| 💊 Has Jan Aushadhi generic | {has_ja} | {100*has_ja//total if total else 0}% |\n")

with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(report_rows, f, ensure_ascii=False, indent=2)

print(f"\nDone!")
print(f"  Total meds resolved: {total}")
print(f"  Confirmed (exact/salt): {confirm} ({100*confirm//total if total else 0}%)")
print(f"  Possible match >=0.92:  {review_hi}")
print(f"  Possible match 0.80+:   {review_lo}")
print(f"  No safe match:          {no_match}")
print(f"  Has JA generic:         {has_ja}")
print(f"\nReport: {OUT_REPORT}")
