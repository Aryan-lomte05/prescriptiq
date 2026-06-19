import json
import zipfile
import sys
import os
import base64

sys.path.append(r"e:\Hackathons\PrescriptIQ\backend")
from lib.ocr_utils import preprocess_image_base64

ZIP_PATH = r"C:\Users\Aryan\Downloads\archive (2).zip"
OCR_RESULTS = r"e:\Hackathons\PrescriptIQ\backend\ocr_text_results.json"
ARTIFACT_DIR = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\ce206c90-73af-459b-815a-8f32bcd704d2"
FINAL_REPORT = os.path.join(ARTIFACT_DIR, "all_129_report.md")

def main():
    print(f"Building full 129-image visual report at {FINAL_REPORT} ...")
    
    # Load the OCR text results we generated earlier
    ocr_map = {}
    if os.path.exists(OCR_RESULTS):
        with open(OCR_RESULTS, "r", encoding="utf-8") as f:
            data = json.load(f)
            for r in data.get("results", []):
                ocr_map[r["image"]] = r

    with open(FINAL_REPORT, "w", encoding="utf-8") as f:
        f.write("# The Ultimate 129 Image Preprocessing & Extraction Report\n\n")
        f.write("Format: **Raw Photo** -> **8-Step Preprocessed Photo** -> **Text Extracted**\n\n---\n")

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        # Get all 129 images
        image_entries = sorted([
            name for name in zf.namelist()
            if name.lower().endswith((".jpg", ".jpeg", ".png"))
            and not name.startswith("__MACOSX")
        ], key=lambda x: int(os.path.splitext(os.path.basename(x))[0]) if os.path.splitext(os.path.basename(x))[0].isdigit() else 9999)

        for name in image_entries:
            basename = os.path.basename(name)
            raw_path = os.path.join(ARTIFACT_DIR, f"raw_{basename}")
            prep_path = os.path.join(ARTIFACT_DIR, f"prep_{basename}")
            
            # Extract raw
            try:
                img_data = zf.read(name)
                with open(raw_path, "wb") as f:
                    f.write(img_data)
            except Exception as e:
                print(f"Failed to read {name}: {e}")
                continue

            # Preprocess
            try:
                img_b64 = base64.b64encode(img_data).decode("utf-8")
                processed_b64 = preprocess_image_base64(img_b64)
                with open(prep_path, "wb") as f:
                    f.write(base64.b64decode(processed_b64))
            except Exception as e:
                print(f"Failed to preprocess {name}: {e}")
                # Use raw as fallback so we at least have an image
                with open(prep_path, "wb") as f:
                    f.write(img_data)

            # Build markdown block
            block = []
            block.append(f"## {basename}")
            
            # Side by side images using markdown table
            block.append("| Raw Photo | Preprocessed Photo |")
            block.append("|-----------|--------------------|")
            block.append(f"| ![{basename}]({raw_path}) | ![{basename}]({prep_path}) |")
            block.append("\n**Extracted Text:**")
            
            # Find extraction
            res = ocr_map.get(basename)
            if not res:
                block.append("> ❌ **No Data**: Image was not processed in the batch run.")
            else:
                status = res.get("status")
                if status == "ok":
                    if not res.get("medicines"):
                        block.append("> 🤷 **No medicines found in image.**")
                    else:
                        for m in res["medicines"]:
                            block.append(f"- `{m.get('text', '')}` *(Conf: {m.get('confidence', '?')})*")
                elif status == "skip":
                    reason = res.get("reason", "unknown")
                    block.append(f"> ⛔ **Skipped**: `{reason}` (Likely corrupt image or not a prescription)")
                elif status == "rate_limit":
                    block.append("> ⏳ **Failed**: Hit Groq API 503 Rate Limit")
                else:
                    block.append(f"> ❌ **Error**: {res.get('error', 'Unknown Error')}")
            
            block.append("\n---\n")
            
            # Append to file
            with open(FINAL_REPORT, "a", encoding="utf-8") as f:
                f.write("\n".join(block))
                
            print(f"Appended {basename} to report")

    print(f"\nDone! Open {FINAL_REPORT} to view all 129 images.")

if __name__ == "__main__":
    main()
