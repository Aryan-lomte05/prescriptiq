"""
OCR-Only Batch Pipeline — PrescriptIQ
Extracts raw text from 129 prescription images and reports extracted medicines per image.
No resolve step — pure OCR output only.
"""
import sys
import os
import json
import zipfile
import httpx
import base64
import io
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ZIP_PATH = r"C:\Users\Aryan\Downloads\archive (2).zip"
API_BASE = "http://localhost:8000/api"
OUTPUT_JSON = r"e:\Hackathons\PrescriptIQ\backend\ocr_text_results.json"
OUTPUT_REPORT = r"e:\Hackathons\PrescriptIQ\backend\ocr_text_report.md"
CHECKPOINT_FILE = r"e:\Hackathons\PrescriptIQ\backend\ocr_checkpoint.json"

# Backoff: wait 15s, 30s, 60s between 503 retries before giving up
RETRY_WAITS = [15, 30, 60]

def load_checkpoint() -> dict:
    """Load already-processed image results from a previous run."""
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_checkpoint(checkpoint: dict):
    """Persist checkpoint so we can resume after rate limit kills the run."""
    with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
        json.dump(checkpoint, f, ensure_ascii=False, indent=2)

def call_with_retry(img_b64: str) -> tuple[int, dict]:
    """
    Calls the OCR endpoint with exponential backoff on 503.
    Returns (http_status_code, response_body_dict).
    """
    for attempt, wait in enumerate([0] + RETRY_WAITS):
        if wait:
            print(f"[RETRY-{attempt}] 503 rate limit, waiting {wait}s...", flush=True)
            time.sleep(wait)
        try:
            resp = httpx.post(
                f"{API_BASE}/ocr",
                json={"image_base64": img_b64, "prescription_type": "auto"},
                timeout=60.0
            )
            if resp.status_code != 503:
                return resp.status_code, resp.json() if resp.content else {}
            # 503 → loop and retry
        except httpx.TimeoutException:
            if attempt == len(RETRY_WAITS):
                return 408, {"error": "timeout"}
    return 503, {"error": "rate_limited_after_retries"}


def main():
    print("=" * 60)
    print("  PrescriptIQ -- OCR Text Extraction Pipeline")
    print("  (No resolve -- pure extraction only)")
    print("=" * 60)

    results = []
    success_count = 0
    fail_count = 0
    total_meds = 0

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        image_entries = sorted([
            name for name in zf.namelist()
            if name.lower().endswith((".jpg", ".jpeg", ".png"))
            and not name.startswith("__MACOSX")
        ], key=lambda x: int(os.path.splitext(os.path.basename(x))[0]) if os.path.splitext(os.path.basename(x))[0].isdigit() else 9999)

        print(f"\n  Found {len(image_entries)} images\n")

        for idx, name in enumerate(image_entries, 1):
            basename = os.path.basename(name)
            print(f"[{idx:3d}/{len(image_entries)}] {basename} ... ", end="", flush=True)

            try:
                img_data = zf.read(name)
                img_b64 = base64.b64encode(img_data).decode("utf-8")

                resp = httpx.post(
                    f"{API_BASE}/ocr",
                    json={"image_base64": img_b64, "prescription_type": "auto"},
                    timeout=45.0
                )

                if resp.status_code == 200:
                    data = resp.json()
                    medicines = data.get("medicines", [])
                    diags = data.get("diagnostic_tests", [])
                    overall_conf = data.get("overall_confidence", "?")
                    prx_type = data.get("prescription_type_detected", "?")

                    success_count += 1
                    total_meds += len(medicines)

                    # Build extracted text summary
                    med_lines = []
                    for m in medicines:
                        name_str = m.get("name", "UNKNOWN")
                        strength = m.get("strength") or ""
                        freq = m.get("frequency") or ""
                        dur = m.get("duration") or ""
                        conf = m.get("confidence", "?")
                        reason = m.get("confidence_reason") or ""
                        illegible = m.get("illegible", False)

                        parts = [name_str]
                        if strength: parts.append(strength)
                        if freq: parts.append(freq)
                        if dur: parts.append(dur)
                        line = " | ".join(parts)
                        if illegible:
                            line = f"[ILLEGIBLE: {m.get('raw_text','')}]"
                        med_lines.append({
                            "text": line,
                            "confidence": conf,
                            "confidence_reason": reason,
                            "illegible": illegible
                        })

                    diag_lines = [d.get("name", "") for d in diags]

                    conf_label = f"overall={overall_conf}"
                    med_names = [m["text"] for m in med_lines]
                    print(f"[OK] {len(medicines)} meds, {conf_label} | {', '.join(med_names[:3])}{'...' if len(med_names) > 3 else ''}")

                    results.append({
                        "image": basename,
                        "status": "ok",
                        "prescription_type": prx_type,
                        "overall_confidence": overall_conf,
                        "medicines": med_lines,
                        "diagnostic_tests": diag_lines,
                        "medicine_count": len(medicines)
                    })

                elif resp.status_code == 422:
                    detail = resp.json().get("detail", {})
                    code = detail.get("code", "unknown") if isinstance(detail, dict) else "unknown"
                    print(f"[SKIP] {code}")
                    fail_count += 1
                    results.append({
                        "image": basename,
                        "status": "skip",
                        "reason": code,
                        "medicines": [],
                        "diagnostic_tests": []
                    })

                elif resp.status_code == 503:
                    print(f"[RATE LIMIT] 503 - waiting 8s...")
                    time.sleep(8)
                    fail_count += 1
                    results.append({
                        "image": basename,
                        "status": "rate_limit",
                        "medicines": [],
                        "diagnostic_tests": []
                    })
                else:
                    print(f"[FAIL] HTTP {resp.status_code}")
                    fail_count += 1
                    results.append({
                        "image": basename,
                        "status": "fail",
                        "http_status": resp.status_code,
                        "medicines": [],
                        "diagnostic_tests": []
                    })

            except Exception as e:
                print(f"[ERR] {str(e)[:60]}")
                fail_count += 1
                results.append({
                    "image": basename,
                    "status": "error",
                    "error": str(e),
                    "medicines": [],
                    "diagnostic_tests": []
                })

            time.sleep(0.3)  # gentle rate limiting

    # Save JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"results": results, "summary": {
            "total": len(results),
            "success": success_count,
            "failed": fail_count,
            "total_medicines_extracted": total_meds
        }}, f, ensure_ascii=False, indent=2)

    # Build markdown report
    lines = []
    lines.append("# PrescriptIQ OCR Text Extraction Report")
    lines.append(f"\n**{success_count}/{len(results)} images successfully extracted**")
    lines.append(f"**Total medicines extracted: {total_meds}**\n")
    lines.append("---\n")

    for r in results:
        lines.append(f"## {r['image']}")
        if r["status"] == "ok":
            lines.append(f"**Type:** {r.get('prescription_type','?')} | **Confidence:** {r.get('overall_confidence','?')}")
            if r["medicines"]:
                lines.append("\n**Medicines extracted:**")
                for m in r["medicines"]:
                    conf_icon = "✅" if m["confidence"] == "high" else "⚠️" if m["confidence"] == "medium" else "❌"
                    reason = f" — *{m['confidence_reason']}*" if m.get("confidence_reason") else ""
                    lines.append(f"- {conf_icon} `{m['text']}`{reason}")
            else:
                lines.append("*No medicines found*")
            if r.get("diagnostic_tests"):
                lines.append(f"\n**Diagnostics:** {', '.join(r['diagnostic_tests'])}")
        elif r["status"] == "skip":
            lines.append(f"⛔ **Skipped:** {r.get('reason', 'unknown')} — image likely blank or not a prescription")
        elif r["status"] == "rate_limit":
            lines.append("⏳ **Rate limited (Groq 503)**")
        else:
            lines.append(f"❌ **Failed:** {r.get('reason', r.get('error', 'unknown'))}")
        lines.append("")

    with open(OUTPUT_REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("\n" + "=" * 60)
    print(f"  DONE")
    print(f"  Success:   {success_count}/{len(results)}")
    print(f"  Failed:    {fail_count}")
    print(f"  Total meds: {total_meds}")
    print(f"  JSON:   {OUTPUT_JSON}")
    print(f"  Report: {OUTPUT_REPORT}")
    print("=" * 60)

if __name__ == "__main__":
    main()
