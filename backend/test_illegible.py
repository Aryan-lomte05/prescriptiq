import base64, requests
from PIL import Image
import io
import time

print("Running Test 1: Illegibility Handling")
img = Image.new('RGB', (400, 300), color=(20, 20, 20))
buf = io.BytesIO()
img.save(buf, format='JPEG', quality=10)
b64 = base64.b64encode(buf.getvalue()).decode()

resp = requests.post("http://localhost:8000/api/ocr",
    json={"image_base64": b64, "prescription_type": "handwritten"})
try:
    print(resp.json())
except Exception as e:
    print(f"Error: {resp.status_code} {resp.text}")
