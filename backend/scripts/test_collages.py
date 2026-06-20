import os
import base64
import json
import httpx
import time
from PIL import Image

IMAGE1 = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\c1415883-4d77-4ce4-b73d-b1d6f1213b6e\media__1781933781142.jpg"
IMAGE2 = r"C:\Users\Aryan\.gemini\antigravity-ide\brain\c1415883-4d77-4ce4-b73d-b1d6f1213b6e\media__1781933781150.jpg"
OUTPUT_DIR = "temp_crops"

def crop_grid(image_path, cols, rows, prefix):
    if not os.path.exists(image_path):
        print(f"Skipping {image_path}, not found.")
        return []
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    img = Image.open(image_path)
    width, height = img.size
    cell_w = width // cols
    cell_h = height // rows
    
    crops = []
    idx = 1
    for r in range(rows):
        for c in range(cols):
            left = c * cell_w
            upper = r * cell_h
            right = left + cell_w
            lower = upper + cell_h
            crop = img.crop((left, upper, right, lower))
            
            # slight margin trim to remove borders
            margin = 5
            crop = crop.crop((margin, margin, cell_w - margin, cell_h - margin))
            
            out_path = os.path.join(OUTPUT_DIR, f"{prefix}_{idx}.jpg")
            crop.save(out_path, quality=95)
            crops.append(out_path)
            idx += 1
    return crops

def run_pipeline():
    crops = []
    crops.extend(crop_grid(IMAGE1, cols=3, rows=3, prefix="img1"))
    crops.extend(crop_grid(IMAGE2, cols=4, rows=2, prefix="img2"))
    
    print(f"Generated {len(crops)} cropped prescriptions.")
    
    report_lines = ["# End-to-End OCR & Resolution Report\n"]
    
    client = httpx.Client(timeout=120)
    
    for i, path in enumerate(crops):
        print(f"\nProcessing {path} ({i+1}/{len(crops)})...")
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
            
        report_lines.append(f"## Prescription {i+1} (`{os.path.basename(path)}`)")
        
        try:
            # 1. OCR
            r_ocr = client.post("http://localhost:8000/api/ocr/dual", json={
                "image_base64": b64,
                "prescription_type": "handwritten"
            })
            if r_ocr.status_code != 200:
                print(f"OCR Error: {r_ocr.text}")
                report_lines.append(f"**OCR Failed**: `{r_ocr.status_code}`\n")
                continue
                
            ocr_data = r_ocr.json()
            model = f"{ocr_data.get('groq_model')} + {ocr_data.get('qwen_model')}"
            meds_ocr = ocr_data.get("medicines", [])
            report_lines.append(f"- **OCR Models**: {model}")
            report_lines.append(f"- **Extracted Medicines**: {len(meds_ocr)}")
            
            if not meds_ocr:
                report_lines.append("- No medicines extracted.\n")
                continue
                
            # 2. Resolve
            # prepare for resolve endpoint
            resolve_payload = {
                "medicines": [{"name": m.get("name"), "strength": m.get("strength"), "form": m.get("form")} for m in meds_ocr]
            }
            
            r_res = client.post("http://localhost:8000/api/resolve", json=resolve_payload)
            if r_res.status_code != 200:
                print(f"Resolve Error: {r_res.text}")
                report_lines.append(f"**Resolve Failed**: `{r_res.status_code}`\n")
                continue
                
            res_data = r_res.json()
            meds_res = res_data.get("results", [])
            
            report_lines.append("### Resolution Results")
            report_lines.append("| Scanned Name | Status | Branded Price | Jan Aushadhi (Generic) Price | Savings |")
            report_lines.append("|---|---|---|---|---|")
            
            for m in meds_res:
                name = m.get("input_name", "?")
                status = (m.get("brand_match") or {}).get("match_found", False)
                
                # branded pricing
                b_price = m.get("branded_price_per_strip")
                b_cost = f"₹{b_price}" if b_price else "N/A"
                
                # generic pricing
                ja = m.get("jan_aushadhi") or {}
                j_price = ja.get("mrp_per_strip")
                j_units = ja.get("units_per_strip", 10)
                j_cost = f"₹{j_price} ({j_units}s)" if j_price else "N/A"
                
                # saving
                if b_price and j_price:
                    saving = f"₹{b_price - j_price:.2f}"
                else:
                    saving = "-"
                    
                report_lines.append(f"| `{name}` | `{status}` | {b_cost} | {j_cost} | **{saving}** |")
                
            report_lines.append("\n")
            
        except Exception as e:
            print(f"Error processing {path}: {e}")
            report_lines.append(f"**Exception**: {e}\n")
            
    with open("report_e2e.md", "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))
        
    print("\nDone! Wrote report_e2e.md")

if __name__ == "__main__":
    run_pipeline()
