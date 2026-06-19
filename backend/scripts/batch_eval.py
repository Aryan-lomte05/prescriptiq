# batch_eval.py -- PrescriptIQ Batch Evaluation Pipeline
# Reads every prescription image from the ZIP, runs it through:
#   1. POST /api/ocr  -- Groq Vision extraction
#   2. POST /api/resolve -- brand match + NPPA + Jan Aushadhi + cost
# Outputs: batch_eval_results.json + batch_eval_results.md

import argparse
import base64
import io
import json
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

import httpx

# Force UTF-8 stdout so rupee sign etc print correctly
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DEFAULT_API = "http://localhost:8000"
SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
RATE_LIMIT_DELAY = 1.2
RESOLVE_DELAY    = 0.3


def b64_from_zip_entry(zip_file, entry_name):
    with zip_file.open(entry_name) as f:
        raw = f.read()
    return base64.b64encode(raw).decode("utf-8")


def ocr_image(client, api, b64):
    try:
        resp = client.post(
            f"{api}/api/ocr",
            json={"image_base64": b64, "prescription_type": "auto"},
            timeout=60.0
        )
        if resp.status_code == 200:
            return {"ok": True, "data": resp.json()}
        try:
            err = resp.json()
        except Exception:
            err = {"message": resp.text[:200]}
        return {"ok": False, "status": resp.status_code, "error": err}
    except Exception as e:
        return {"ok": False, "status": 0, "error": {"message": str(e)}}


def resolve_medicines(client, api, medicines):
    if not medicines:
        return {"ok": True, "data": {"results": []}}
    payload = [
        {
            "name": m.get("name", ""),
            "strength": m.get("strength"),
            "form": m.get("form", "unknown"),
            "frequency": m.get("frequency"),
            "duration": m.get("duration"),
        }
        for m in medicines if m.get("name", "").strip()
    ]
    if not payload:
        return {"ok": True, "data": {"results": []}}
    try:
        resp = client.post(
            f"{api}/api/resolve",
            json={"medicines": payload, "symptoms": [], "patient_pincode": ""},
            timeout=60.0
        )
        if resp.status_code == 200:
            return {"ok": True, "data": resp.json()}
        try:
            err = resp.json()
        except Exception:
            err = {"message": resp.text[:200]}
        return {"ok": False, "status": resp.status_code, "error": err}
    except Exception as e:
        return {"ok": False, "status": 0, "error": {"message": str(e)}}


def compute_savings(resolve_result):
    total = 0.0
    for r in resolve_result.get("results", []):
        proj = r.get("cost_projection") or {}
        if proj.get("projection_available"):
            course = proj.get("course") or {}
            saving = course.get("saving", 0) or max(0, course.get("branded", 0) - course.get("generic", 0))
            total += max(0, saving or 0)
    return total


def main():
    parser = argparse.ArgumentParser(description="PrescriptIQ Batch Evaluation")
    parser.add_argument("--zip", required=True)
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out", default="batch_eval_results.json")
    args = parser.parse_args()

    zip_path = Path(args.zip)
    if not zip_path.exists():
        print(f"[ERROR] ZIP not found: {zip_path}")
        sys.exit(1)

    print("\n" + "="*60)
    print("  PrescriptIQ Batch Evaluation Pipeline")
    print(f"  API: {args.api}")
    print(f"  ZIP: {zip_path.name}")
    print("="*60 + "\n")

    with zipfile.ZipFile(zip_path, "r") as zf:
        all_entries = [
            e for e in zf.namelist()
            if Path(e).suffix.lower() in SUPPORTED_EXTS
            and not Path(e).name.startswith(".")
        ]

    all_entries.sort(key=lambda x: int(Path(x).stem) if Path(x).stem.isdigit() else 0)
    if args.limit:
        all_entries = all_entries[:args.limit]

    total = len(all_entries)
    print(f"  Found {total} prescription images to process\n")

    results = []
    stats = {
        "total": total,
        "ocr_success": 0, "ocr_failed": 0,
        "resolve_success": 0, "resolve_failed": 0,
        "total_medicines_extracted": 0,
        "total_matched_to_database": 0,
        "total_nppa_found": 0,
        "total_jan_aushadhi_found": 0,
        "total_savings_inr": 0.0,
        "avg_savings_per_prescription": 0.0,
        "prescriptions_with_generics": 0,
        "prescriptions_with_diagnostics": 0,
        "confidence_high": 0, "confidence_medium": 0, "confidence_low": 0,
    }

    with httpx.Client() as client:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for idx, entry in enumerate(all_entries, 1):
                img_name = Path(entry).name
                print(f"[{idx:3d}/{total}] {img_name} ... ", end="", flush=True)

                rec = {
                    "index": idx, "image": img_name,
                    "ocr": None, "resolve": None,
                    "savings_inr": 0.0,
                    "medicines_extracted": [], "diagnostic_tests": [],
                    "error": None
                }

                # Step 1: OCR
                b64 = b64_from_zip_entry(zf, entry)
                ocr_result = ocr_image(client, args.api, b64)
                time.sleep(RATE_LIMIT_DELAY)

                if not ocr_result["ok"]:
                    rec["error"] = f"OCR_FAILED({ocr_result.get('status','?')}): {str(ocr_result.get('error',''))[:100]}"
                    print(f"[FAIL] OCR {ocr_result.get('status', '?')}")
                    results.append(rec)
                    stats["ocr_failed"] += 1
                    continue

                ocr_data = ocr_result["data"]
                medicines = ocr_data.get("medicines", [])
                diagnostic_tests = ocr_data.get("diagnostic_tests", [])
                overall_conf = ocr_data.get("overall_confidence", "low")

                rec["ocr"] = {
                    "prescription_type": ocr_data.get("prescription_type_detected"),
                    "overall_confidence": overall_conf,
                    "medicine_count": len(medicines),
                    "diagnostic_count": len(diagnostic_tests),
                    "model": ocr_data.get("model_used", "")
                }
                rec["medicines_extracted"] = [
                    {"name": m.get("name"), "strength": m.get("strength"), "confidence": m.get("confidence")}
                    for m in medicines
                ]
                rec["diagnostic_tests"] = [t.get("name") for t in diagnostic_tests]

                stats["ocr_success"] += 1
                stats["total_medicines_extracted"] += len(medicines)
                if diagnostic_tests:
                    stats["prescriptions_with_diagnostics"] += 1
                conf_map = {"high": "confidence_high", "medium": "confidence_medium", "low": "confidence_low"}
                stats[conf_map.get(overall_conf, "confidence_low")] += 1

                print(f"[OCR OK] {len(medicines)} meds, {overall_conf} conf  ", end="", flush=True)

                # Step 2: Resolve
                resolve_result = resolve_medicines(client, args.api, medicines)
                time.sleep(RESOLVE_DELAY)

                if not resolve_result["ok"]:
                    rec["error"] = f"RESOLVE_FAILED({resolve_result.get('status','?')}): {str(resolve_result.get('error',''))[:100]}"
                    print(f"[FAIL] Resolve {resolve_result.get('status', '?')}")
                    results.append(rec)
                    stats["resolve_failed"] += 1
                    continue

                resolve_data = resolve_result["data"]
                results_list = resolve_data.get("results", [])

                matched   = sum(1 for r in results_list if r.get("brand_match_found"))
                nppa_found = sum(1 for r in results_list if (r.get("nppa") or {}).get("found"))
                ja_found   = sum(1 for r in results_list if (r.get("jan_aushadhi") or {}).get("found"))
                savings    = compute_savings(resolve_data)

                rec["resolve"] = {
                    "medicines_resolved": len(results_list),
                    "brand_matched": matched,
                    "nppa_found": nppa_found,
                    "jan_aushadhi_found": ja_found,
                    "savings_inr": round(savings, 2),
                }
                rec["savings_inr"] = round(savings, 2)

                stats["resolve_success"] += 1
                stats["total_matched_to_database"] += matched
                stats["total_nppa_found"] += nppa_found
                stats["total_jan_aushadhi_found"] += ja_found
                stats["total_savings_inr"] += savings
                if ja_found > 0:
                    stats["prescriptions_with_generics"] += 1

                print(f"[RESOLVE OK] match={matched}/{len(results_list)} NPPA={nppa_found} JA={ja_found} Rs.{savings:.0f}")
                results.append(rec)

    if stats["ocr_success"] > 0:
        stats["avg_savings_per_prescription"] = round(
            stats["total_savings_inr"] / stats["ocr_success"], 2
        )

    output = {
        "run_at": datetime.now().isoformat(),
        "api": args.api,
        "zip": str(zip_path),
        "stats": stats,
        "results": results
    }

    out_path = Path(args.out)
    out_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nResults saved -> {out_path.absolute()}")

    report_path = out_path.with_suffix(".md")
    generate_report(output, report_path)
    print(f"Report  saved -> {report_path.absolute()}")

    s = stats
    print("\n" + "="*60)
    print(f"  BATCH EVALUATION SUMMARY -- {total} prescriptions")
    print("="*60)
    print(f"  OCR Success:          {s['ocr_success']}/{total}")
    print(f"  Resolve Success:      {s['resolve_success']}/{total}")
    print(f"  Total medicines:      {s['total_medicines_extracted']}")
    print(f"  Matched to DB:        {s['total_matched_to_database']}")
    print(f"  NPPA ceiling found:   {s['total_nppa_found']}")
    print(f"  Jan Aushadhi listed:  {s['total_jan_aushadhi_found']}")
    print(f"  Has generics:         {s['prescriptions_with_generics']} Rx")
    print(f"  Has diagnostics:      {s['prescriptions_with_diagnostics']} Rx")
    print(f"  Total savings:        Rs. {s['total_savings_inr']:.2f}")
    print(f"  Avg savings/Rx:       Rs. {s['avg_savings_per_prescription']:.2f}")
    print(f"  Conf high/med/low:    {s['confidence_high']} / {s['confidence_medium']} / {s['confidence_low']}")
    print("="*60 + "\n")


def generate_report(output, path):
    s = output["stats"]
    results = output["results"]

    lines = [
        "# PrescriptIQ - Batch Evaluation Report",
        f"\n**Run at:** {output['run_at']}  ",
        f"**API:** {output['api']}  ",
        f"**Source:** `{Path(output['zip']).name}`  ",
        f"**Total images:** {s['total']}\n",
        "---\n",
        "## Summary Statistics\n",
        "| Metric | Value |",
        "|---|---|",
        f"| OCR Success Rate | {s['ocr_success']}/{s['total']} |",
        f"| Resolve Success Rate | {s['resolve_success']}/{s['total']} |",
        f"| Total Medicines Extracted | {s['total_medicines_extracted']} |",
        f"| Matched to Brand DB | {s['total_matched_to_database']} |",
        f"| NPPA Ceiling Price Found | {s['total_nppa_found']} |",
        f"| Jan Aushadhi Generic Found | {s['total_jan_aushadhi_found']} |",
        f"| Prescriptions with Generic Options | {s['prescriptions_with_generics']} |",
        f"| Prescriptions with Diagnostic Tests | {s['prescriptions_with_diagnostics']} |",
        f"| **Total Potential Savings** | **Rs. {s['total_savings_inr']:.2f}** |",
        f"| **Avg Savings per Prescription** | **Rs. {s['avg_savings_per_prescription']:.2f}** |",
        f"| High Confidence OCR | {s['confidence_high']} |",
        f"| Medium Confidence OCR | {s['confidence_medium']} |",
        f"| Low Confidence OCR | {s['confidence_low']} |",
        "\n---\n",
        "## Per-Prescription Results\n",
        "| # | Image | Medicines | Confidence | Matched | NPPA | JA Generic | Savings | Status |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for r in results:
        ocr = r.get("ocr") or {}
        res = r.get("resolve") or {}
        status = "OK" if r.get("resolve") else ("OCR-ONLY" if r.get("ocr") else "FAIL")
        med_names = ", ".join(
            f"{m['name']}" + (f" {m['strength']}" if m.get("strength") else "")
            for m in r.get("medicines_extracted", [])[:3]
        )
        if len(r.get("medicines_extracted", [])) > 3:
            med_names += f" +{len(r['medicines_extracted'])-3} more"
        if not med_names:
            med_names = "_none_"

        lines.append(
            f"| {r['index']} | `{r['image']}` | {med_names} | "
            f"{ocr.get('overall_confidence', '-')} | "
            f"{res.get('brand_matched', '-')}/{ocr.get('medicine_count', '-')} | "
            f"{res.get('nppa_found', '-')} | "
            f"{res.get('jan_aushadhi_found', '-')} | "
            f"Rs.{r.get('savings_inr', 0):.0f} | "
            f"{status} |"
        )

    failures = [r for r in results if r.get("error")]
    if failures:
        lines += ["\n---\n", "## Failures\n", "| Image | Error |", "|---|---|"]
        for r in failures:
            lines.append(f"| `{r['image']}` | {str(r['error'])[:120]} |")

    top_savings = sorted(results, key=lambda r: r.get("savings_inr", 0), reverse=True)[:10]
    lines += ["\n---\n", "## Top 10 by Potential Savings\n",
              "| # | Image | Medicines | Savings |", "|---|---|---|---|"]
    for r in top_savings:
        meds = ", ".join(m["name"] for m in r.get("medicines_extracted", [])[:2])
        lines.append(f"| {r['index']} | `{r['image']}` | {meds or '-'} | Rs.{r.get('savings_inr', 0):.2f} |")

    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
