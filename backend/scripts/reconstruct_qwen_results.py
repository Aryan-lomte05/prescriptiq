"""
Reconstruct qwen_results.json from the partially-written comparison report markdown.
The comparison file was written image-by-image, so images 1-76 are fully there.
We parse the Qwen sections and build a proper results JSON without re-running the model.
"""
import re, json, sys, io, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

COMPARISON_MD = "C:/Users/Aryan/.gemini/antigravity-ide/brain/ce206c90-73af-459b-815a-8f32bcd704d2/qwen_vs_llama_comparison.md"
OUT_JSON      = "e:/Hackathons/PrescriptIQ/backend/qwen_results.json"

with open(COMPARISON_MD, encoding='utf-8', errors='replace') as f:
    content = f.read()

# Split into per-image blocks
image_blocks = re.split(r'\n## (\d+\.jpg)\n', content)

results = []
i = 1
while i < len(image_blocks) - 1:
    img_name  = image_blocks[i]          # e.g. "5.jpg"
    img_body  = image_blocks[i + 1]      # everything until next ## heading
    i += 2

    # Find the Qwen section
    qwen_match = re.search(
        r'### 🟠 Qwen2\.5-VL-72B.*?\n(.*?)(?=\n### |\n---|\Z)',
        img_body, re.DOTALL
    )
    if not qwen_match:
        continue

    qwen_block = qwen_match.group(1).strip()

    # Parse overall confidence + type from first line: "**Overall conf:** high | **Type:** handwritten"
    conf_match = re.search(r'\*\*Overall conf:\*\*\s*(\w+)', qwen_block)
    type_match = re.search(r'\*\*Type:\*\*\s*(\w+)', qwen_block)
    overall_conf = conf_match.group(1) if conf_match else "unknown"
    ptype        = type_match.group(1) if type_match else "unknown"

    # Parse medicine lines: "- {icon} `name | strength | frequency`"
    medicines = []
    med_lines = re.findall(r'- ([✅⚠️❌])\s+`([^`]+)`', qwen_block)
    reason_lines = re.findall(r'  - \*([^*]+)\*', qwen_block)

    for idx, (icon, raw) in enumerate(med_lines):
        parts = [p.strip() for p in raw.split('|')]
        name     = parts[0] if len(parts) > 0 else raw
        strength = parts[1] if len(parts) > 1 else None
        freq     = parts[2] if len(parts) > 2 else None
        conf = "high" if icon == "✅" else "medium" if icon == "⚠️" else "low"
        reason = reason_lines[idx].strip() if idx < len(reason_lines) else None
        medicines.append({
            "name": name,
            "strength": strength,
            "frequency": freq,
            "confidence": conf,
            "confidence_reason": reason
        })

    if not medicines:
        # Check for error/no-data lines
        if "❌" in qwen_block or "⏳" in qwen_block or "⚠️ JSON" in qwen_block:
            status = "error"
        else:
            status = "ok"  # model returned 0 meds (e.g. blank prescription)
    else:
        status = "ok"

    results.append({
        "image": img_name,
        "qwen_status": status,
        "overall_confidence": overall_conf,
        "prescription_type": ptype,
        "medicines": medicines,
        "_reconstructed_from": "qwen_vs_llama_comparison.md"
    })

# Save
out = {
    "model": "qwen/qwen2.5-vl-72b-instruct",
    "preprocessing": "8-step CV pipeline",
    "source": "reconstructed from comparison report (images 1-76)",
    "results": results
}
with open(OUT_JSON, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

total_meds = sum(len(r["medicines"]) for r in results)
print(f"Reconstructed {len(results)} images, {total_meds} medicines")
print(f"Written to: {OUT_JSON}")
print()
print("Sample:")
for r in results[:5]:
    meds = [m["name"] for m in r["medicines"]]
    print(f"  {r['image']:10s} {len(r['medicines'])} meds {r['overall_confidence']:8s} | {', '.join(meds[:3])}")
