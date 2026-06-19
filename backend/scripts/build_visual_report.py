import json
import zipfile
import sys
import os

sys.path.append(r"e:\Hackathons\PrescriptIQ\backend")
from lib.resolver import resolve_brand

ZIP_PATH = r"C:\Users\Aryan\Downloads\archive (2).zip"
OCR_RESULTS = r"e:\Hackathons\PrescriptIQ\backend\ocr_text_results.json"
ARTIFACT_DIR = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\ce206c90-73af-459b-815a-8f32bcd704d2"
FINAL_REPORT = os.path.join(ARTIFACT_DIR, "full_visual_report.md")

def main():
    if not os.path.exists(OCR_RESULTS):
        print("OCR results not found!")
        return

    with open(OCR_RESULTS, "r", encoding="utf-8") as f:
        data = json.load(f)

    results = data.get("results", [])
    
    # Initialize the markdown file
    with open(FINAL_REPORT, "w", encoding="utf-8") as f:
        f.write("# End-to-End Visual Report (OCR + Resolver)\n\n")
        f.write("This report shows the raw image directly alongside the text we extracted, and the final resolved drug from the dataset.\n\n---\n")

    print(f"Building visual report... Watch {FINAL_REPORT} in your editor!")

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        for r in results:
            if r.get("status") != "ok" or not r.get("medicines"):
                continue

            img_name = r['image'] # e.g., "1.jpg"
            zip_internal_path = f"data/{img_name}"
            
            # Extract image to artifact dir so markdown can embed it
            out_img_path = os.path.join(ARTIFACT_DIR, img_name)
            try:
                img_data = zf.read(zip_internal_path)
                with open(out_img_path, "wb") as img_f:
                    img_f.write(img_data)
            except Exception as e:
                print(f"Could not extract {zip_internal_path}: {e}")
                continue
            
            # Build markdown block for this image
            block = []
            block.append(f"## {img_name}")
            block.append(f"![{img_name}]({out_img_path})\n")
            block.append(f"**Extracted Type:** {r.get('prescription_type', '?')} | **Overall Confidence:** {r.get('overall_confidence', '?')}\n")
            
            for m in r["medicines"]:
                raw_text = m.get("text", "")
                ocr_conf = m.get("confidence", "?")
                
                # Resolve it
                name_part = raw_text.split(" | ")[0].strip()
                res = resolve_brand(name_part)
                
                match_status = res.get("match_status", "none")
                match_method = res.get("method", "unmatched")
                
                block.append(f"### Extracted: `{raw_text}` (Conf: {ocr_conf})")
                    
                if match_status == "none":
                    block.append("> ❌ **Unresolved** - No match in dataset")
                else:
                    brand = res.get("brand", {})
                    method_badge = f"🟢 **{match_method.upper()} MATCH**"
                    if match_status == "medium":
                        method_badge = f"🟡 **{match_method.upper()} MATCH (Ambiguous)**"
                    
                    block.append(f"> {method_badge}")
                    block.append(f"> **Matched Brand:** {brand.get('name', '?')} | **Composition:** {brand.get('composition', 'Unknown')}")
                block.append("\n")
            
            block.append("---\n")
            
            # Append to file (real-time stream to the artifact)
            with open(FINAL_REPORT, "a", encoding="utf-8") as f:
                f.write("\n".join(block))
                
            print(f"Added {img_name} to report")

    print("Done!")

if __name__ == "__main__":
    main()
