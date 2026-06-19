import base64
import requests
import json
import sys

image_path = r"C:\Users\Aryan\Downloads\WhatsApp Image 2026-06-18 at 23.38.11.jpeg"

try:
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
except FileNotFoundError:
    print(f"Error: Could not find image at {image_path}")
    sys.exit(1)

payload = {
    "image_base64": b64,
    "prescription_type": "handwritten"
}

print("Sending image to PrescriptIQ OCR API...")
print("(This runs CLAHE contrast enhancement, Otsu binarization, Deskewing, and then hits the Groq Vision model)")

try:
    response = requests.post("http://localhost:8000/api/ocr", json=payload)
    print("\n=== OCR RESPONSE ===")
    print(json.dumps(response.json(), indent=2))
except Exception as e:
    print(f"\nRequest failed: {e}")
