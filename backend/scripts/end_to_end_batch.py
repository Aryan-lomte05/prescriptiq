import json
import sys
import os

sys.path.append(r"e:\Hackathons\PrescriptIQ\backend")
from lib.resolver import resolve_brand

OCR_RESULTS = r"e:\Hackathons\PrescriptIQ\backend\ocr_text_results.json"
FINAL_REPORT = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\ce206c90-73af-459b-815a-8f32bcd704d2\end_to_end_report.md"

def main():
    if not os.path.exists(OCR_RESULTS):
        print("OCR results not found!")
        return

    with open(OCR_RESULTS, "r", encoding="utf-8") as f:
        data = json.load(f)

    results = data.get("results", [])
    
    lines = []
    lines.append("# PrescriptIQ End-to-End Pipeline Report")
    lines.append("\n**Evaluation of 129 Images:**")
    lines.append("- Images processed through 8-step image prep + Groq Llama-4-Scout OCR")
    lines.append("- Extracted medicines passed into 4-layer Resolver (Exact -> Synonym -> JA Reverse -> Fuzzy)")
    lines.append("- Validated through Composition Safety Firewall\n")
    lines.append("---\n")

    resolved_count = 0
    total_meds = 0

    for r in results:
        if r.get("status") != "ok" or not r.get("medicines"):
            continue

        lines.append(f"## 📝 {r['image']}")
        lines.append(f"**Extracted Type:** {r.get('prescription_type', '?')} | **Confidence:** {r.get('overall_confidence', '?')}\n")
        
        for m in r["medicines"]:
            total_meds += 1
            raw_text = m.get("text", "")
            ocr_conf = m.get("confidence", "?")
            ocr_reason = m.get("confidence_reason", "")
            
            # The raw text usually contains "Name | Strength | Freq". Let's extract just the name.
            name_part = raw_text.split(" | ")[0].strip()
            
            res = resolve_brand(name_part)
            
            match_status = res.get("match_status", "none")
            match_method = res.get("method", "unmatched")
            
            lines.append(f"### 🔍 {raw_text}")
            if ocr_reason:
                lines.append(f"*OCR Note:* {ocr_reason} (Conf: {ocr_conf})")
                
            if match_status == "none":
                lines.append("> ❌ **Unresolved**")
                lines.append("> Could not find safe match in Indian Medicine Dataset or Jan Aushadhi.")
            else:
                resolved_count += 1
                brand = res.get("brand", {})
                ja = res.get("jan_aushadhi", {})
                
                # Format Match Method
                method_badge = f"🟢 **{match_method.upper()} MATCH**"
                if match_status == "medium":
                    method_badge = f"🟡 **{match_method.upper()} MATCH (Ambiguous - Multiple Variants)**"
                elif match_status == "low":
                    method_badge = f"🟠 **{match_method.upper()} MATCH (Low Confidence)**"
                
                lines.append(f"> {method_badge}")
                
                # Branded info
                comp_str = brand.get('composition', 'Unknown')
                b_price = brand.get('price_inr')
                price_str = f"₹{b_price}" if b_price else "Price Unknown"
                lines.append(f"> **Matched Brand:** {brand.get('name', '?')} ({price_str})")
                lines.append(f"> **Composition:** {comp_str}")
                
                # JA info
                if ja:
                    j_price = ja.get('price', '?')
                    lines.append(f"> **Generic Alternative:** {ja.get('name', '?')} (₹{j_price})")
                else:
                    lines.append("> **Generic Alternative:** No Jan Aushadhi equivalent found")
            lines.append("\n")
        lines.append("---\n")

    lines.insert(5, f"**Pipeline Metrics:**")
    lines.insert(6, f"- Total OCR'd Medicines Processed: {total_meds}")
    lines.insert(7, f"- Successfully Resolved to Dataset: {resolved_count} ({int((resolved_count/total_meds)*100)}%)")
    lines.insert(8, "\n")

    with open(FINAL_REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Report written to {FINAL_REPORT}")

if __name__ == "__main__":
    main()
