"""
Qwen2.5-VL-72B vs Llama-4-Scout Comparison Pipeline
=====================================================
Runs ALL 129 prescription images through Qwen2.5-VL-72B via OpenRouter
using the EXACT same prompt and same preprocessed images as Groq/Llama-4-Scout.

Sends PREPROCESSED images (the prep_N.jpg files already saved in ARTIFACT_DIR)
so the ONLY variable is the model. Fair apples-to-apples comparison.

$1 budget / ~$0.12-0.15 estimated cost for 129 images.
"""
import os
import sys
import json
import zipfile
import base64
import time
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Load .env manually
def load_env():
    env_path = r"e:\Hackathons\PrescriptIQ\backend\.env"
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

load_env()

from openai import OpenAI

ZIP_PATH = r"C:\Users\Aryan\Downloads\archive (2).zip"
GROQ_RESULTS_PATH = r"e:\Hackathons\PrescriptIQ\backend\ocr_text_results.json"
ARTIFACT_DIR = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\ce206c90-73af-459b-815a-8f32bcd704d2"
OUTPUT_JSON = r"e:\Hackathons\PrescriptIQ\backend\qwen_results.json"
COMPARISON_REPORT = os.path.join(ARTIFACT_DIR, "qwen_vs_llama_comparison.md")

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
QWEN_MODEL = "qwen/qwen2.5-vl-72b-instruct"

# Exact same prompt used with Groq/Llama
OCR_SYSTEM_PROMPT = """You are a prescription parsing assistant. Your ONLY job is to extract what is written on the prescription image. Return strict JSON matching this exact schema:
{
  "medicines": [
    {
      "name": "exact text as written on the prescription",
      "strength": "e.g. 500mg or null",
      "form": "tablet|capsule|syrup|injection|drops|cream|null",
      "frequency": "e.g. 1-0-1 or OD or BD or TDS or null",
      "duration": "e.g. 5 days or null",
      "confidence": "high|medium|low",
      "confidence_reason": "one sentence explaining WHY this confidence level",
      "illegible": false,
      "raw_text": null
    }
  ],
  "diagnostic_tests": [{"name": "string", "confidence": "high|medium|low"}],
  "prescription_type": "printed|handwritten|mixed",
  "overall_confidence": "high|medium|low"
}
MANDATORY RULES:
- Handwriting can be ambiguous. Use your clinical knowledge of common Indian brand names and drug terminology.
- confidence_reason MUST be a specific, factual observation about THIS medicine's legibility.
- Set illegible:true and raw_text to the raw characters if a medicine name cannot be confidently read.
- NEVER add diagnoses, conditions, or clinical recommendations.
- Confidence: high=clearly readable, medium=partially readable but identifiable, low=barely readable.
- Return ONLY valid JSON. No explanations, no markdown, no extra text."""


def call_qwen(img_b64: str, image_name: str) -> dict:
    """Call Qwen2.5-VL-72B via OpenRouter with exponential backoff."""
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY,
    )

    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=QWEN_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{img_b64}"
                                }
                            },
                            {
                                "type": "text",
                                "text": OCR_SYSTEM_PROMPT
                            }
                        ]
                    }
                ],
                temperature=0.0,
                max_tokens=1500,
                extra_headers={
                    "HTTP-Referer": "https://prescriptiq.app",
                    "X-Title": "PrescriptIQ"
                }
            )

            raw = response.choices[0].message.content or "{}"
            cleaned = raw.strip()
            if cleaned.startswith("```json"):
                cleaned = cleaned[7:]
            elif cleaned.startswith("```"):
                cleaned = cleaned[3:]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]

            parsed = json.loads(cleaned.strip())
            return {"status": "ok", "data": parsed}

        except json.JSONDecodeError as e:
            return {"status": "json_error", "error": str(e), "raw": raw}
        except Exception as e:
            err_str = str(e).lower()
            if "rate" in err_str or "429" in err_str:
                wait = 15 * (2 ** attempt)
                print(f"  [RATE LIMIT] Waiting {wait}s...", flush=True)
                time.sleep(wait)
            elif "402" in err_str or "insufficient" in err_str:
                print(f"  [INSUFFICIENT CREDITS] Out of OpenRouter budget!", flush=True)
                return {"status": "no_credits", "error": str(e)}
            else:
                return {"status": "error", "error": str(e)}

    return {"status": "rate_limit_exhausted"}


def main():
    print("=" * 65)
    print("  Qwen2.5-VL-72B vs Llama-4-Scout — Head-to-Head")
    print("  Model: qwen/qwen2.5-vl-72b-instruct via OpenRouter")
    print("  Images: PREPROCESSED (same 8-step pipeline as Groq run)")
    print("  Only variable: model. Fair head-to-head.")
    print("=" * 65)

    # Load Groq results for comparison
    groq_map = {}
    if os.path.exists(GROQ_RESULTS_PATH):
        with open(GROQ_RESULTS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            for r in data.get("results", []):
                groq_map[r["image"]] = r
        print(f"\n  Loaded {len(groq_map)} Groq results for comparison")
    else:
        print("\n  ⚠  No Groq results found — will run Qwen only")

    qwen_results = []
    ok_count = 0
    fail_count = 0
    total_meds_qwen = 0

    # Initialize comparison report
    with open(COMPARISON_REPORT, "w", encoding="utf-8") as f:
        f.write("# Qwen2.5-VL-72B vs Llama-4-Scout — Head-to-Head OCR Comparison\n\n")
        f.write("| Setting | Groq Llama-4-Scout | Qwen2.5-VL-72B |\n")
        f.write("|---|---|---|\n")
        f.write("| Preprocessing | 8-step pipeline | Raw image (no preprocessing) |\n")
        f.write("| Provider | Groq | OpenRouter |\n")
        f.write("| Parameters | ~17B | 72B |\n")
        f.write("| Specialization | General multimodal | Document/OCR specialist |\n\n")
        f.write("---\n\n")

    # Get all 129 preprocessed images from ARTIFACT_DIR (prep_N.jpg files)
    # These were created by the build_full_visual_report.py script
    prep_images = sorted([
        f for f in os.listdir(ARTIFACT_DIR)
        if f.startswith("prep_") and f.lower().endswith((".jpg", ".jpeg", ".png"))
    ], key=lambda x: int(os.path.splitext(x.replace("prep_", ""))[0])
                     if os.path.splitext(x.replace("prep_", ""))[0].isdigit() else 9999)

    print(f"\n  {len(prep_images)} preprocessed images found in artifact dir\n")

    if True:  # keep indentation consistent with original
        image_entries = prep_images

        for idx, prep_file in enumerate(image_entries, 1):
            basename = prep_file.replace("prep_", "")  # e.g. "1.jpg"
            print(f"[{idx:3d}/{len(image_entries)}] {basename} ... ", end="", flush=True)

            try:
                prep_path = os.path.join(ARTIFACT_DIR, prep_file)
                with open(prep_path, "rb") as img_f:
                    img_data = img_f.read()
                img_b64 = base64.b64encode(img_data).decode("utf-8")
            except Exception as e:
                print(f"[READ ERR] {e}")
                fail_count += 1
                continue

            result = call_qwen(img_b64, basename)

            if result["status"] == "no_credits":
                print(f"\n\n  ❌ OUT OF CREDITS — stopped at image {idx}. Saving partial results.")
                break

            # Build record
            record = {"image": basename, "qwen_status": result["status"]}

            if result["status"] == "ok":
                data = result["data"]
                meds = data.get("medicines", [])
                ok_count += 1
                total_meds_qwen += len(meds)
                record["medicines"] = meds
                record["overall_confidence"] = data.get("overall_confidence", "?")
                record["prescription_type"] = data.get("prescription_type", "?")
                record["diagnostic_tests"] = data.get("diagnostic_tests", [])

                med_names = [m.get("name", "?") for m in meds[:3]]
                conf = data.get("overall_confidence", "?")
                print(f"[OK] {len(meds)} meds, {conf} | {', '.join(med_names)}")
            else:
                fail_count += 1
                record["medicines"] = []
                record["error"] = result.get("error", "unknown")
                print(f"[{result['status'].upper()}] {result.get('error','')[:50]}")

            qwen_results.append(record)

            # Write this image's comparison block to report immediately (streaming)
            groq_rec = groq_map.get(basename, {})
            _write_comparison_block(COMPARISON_REPORT, basename, groq_rec, record)

            time.sleep(0.5)  # gentle pacing

    # Save JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump({
            "model": QWEN_MODEL,
            "preprocessing": "8-step CV pipeline (same as Groq run)",
            "results": qwen_results,
            "summary": {
                "total": len(qwen_results),
                "success": ok_count,
                "failed": fail_count,
                "total_medicines_extracted": total_meds_qwen
            }
        }, f, ensure_ascii=False, indent=2)

    # Write final summary to report
    groq_ok = sum(1 for r in groq_map.values() if r.get("status") == "ok")
    with open(COMPARISON_REPORT, "a", encoding="utf-8") as f:
        f.write("\n---\n\n## Summary\n\n")
        f.write("| Metric | Groq Llama-4-Scout | Qwen2.5-VL-72B |\n")
        f.write("|---|---|---|\n")
        f.write(f"| Images successfully extracted | {groq_ok}/129 | {ok_count}/{len(qwen_results)} |\n")
        f.write(f"| Total medicines extracted | {sum(len(r.get('medicines',[])) for r in groq_map.values())} | {total_meds_qwen} |\n")
        f.write(f"| Preprocessing | 8-step CV pipeline | 8-step CV pipeline (same) |\n")
        f.write(f"| Winner | TBD | TBD |\n")

    print(f"\n{'=' * 65}")
    print(f"  DONE")
    print(f"  Qwen success:  {ok_count}/{len(qwen_results)}")
    print(f"  Groq success:  {groq_ok}/129 (from previous run)")
    print(f"  Report: {COMPARISON_REPORT}")
    print(f"{'=' * 65}")


def _write_comparison_block(report_path: str, basename: str, groq_rec: dict, qwen_rec: dict):
    raw_img  = ("/" + os.path.join(ARTIFACT_DIR, f"raw_{basename}").replace("\\", "/")).replace("//", "/")
    prep_img = ("/" + os.path.join(ARTIFACT_DIR, f"prep_{basename}").replace("\\", "/")).replace("//", "/")

    lines = []
    lines.append(f"## {basename}\n")

    # Images side by side
    lines.append("| Raw Photo | Preprocessed Photo |")
    lines.append("|-----------|--------------------|")
    lines.append(f"| ![{basename}]({raw_img}) | ![{basename}]({prep_img}) |")
    lines.append("")

    # --- Groq block ---
    lines.append("### 🔵 Groq Llama-4-Scout *(8-step preprocessed)*")
    groq_status = groq_rec.get("status", "no_data")
    if groq_status == "ok" and groq_rec.get("medicines"):
        lines.append(f"**Overall conf:** {groq_rec.get('overall_confidence','?')} | **Type:** {groq_rec.get('prescription_type','?')}")
        for m in groq_rec["medicines"]:
            conf = m.get("confidence", "?")
            icon = "✅" if conf == "high" else "⚠️" if conf == "medium" else "❌"
            text = m.get("text", m.get("name", "?"))
            lines.append(f"- {icon} `{text}` *(conf: {conf})*")
    elif groq_status == "rate_limit":
        lines.append("- ⏳ Rate limited")
    elif groq_status == "skip":
        lines.append(f"- ⛔ Skipped: `{groq_rec.get('reason','?')}`")
    else:
        lines.append("- ❌ No data")
    lines.append("")

    # --- Qwen block ---
    lines.append("### 🟠 Qwen2.5-VL-72B *(same preprocessed image)*")
    qwen_status = qwen_rec.get("qwen_status", "no_data")
    if qwen_status == "ok" and qwen_rec.get("medicines"):
        lines.append(f"**Overall conf:** {qwen_rec.get('overall_confidence','?')} | **Type:** {qwen_rec.get('prescription_type','?')}")
        for m in qwen_rec["medicines"]:
            conf = m.get("confidence", "?")
            icon = "✅" if conf == "high" else "⚠️" if conf == "medium" else "❌"
            name = m.get("name", "?")
            strength = f" | {m.get('strength')}" if m.get("strength") else ""
            freq = f" | {m.get('frequency')}" if m.get("frequency") else ""
            reason = m.get("confidence_reason", "")
            lines.append(f"- {icon} `{name}{strength}{freq}`")
            if reason:
                lines.append(f"  - *{reason[:100]}*")
    elif qwen_status == "no_credits":
        lines.append("- ❌ Out of OpenRouter credits")
    elif qwen_status == "rate_limit_exhausted":
        lines.append("- ⏳ Rate limit exhausted")
    elif qwen_status == "json_error":
        lines.append("- ⚠️ JSON parse error from model")
    else:
        lines.append(f"- ❌ {qwen_rec.get('error', qwen_status)[:80]}")
    lines.append("")

    lines.append("---\n")

    with open(report_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()

