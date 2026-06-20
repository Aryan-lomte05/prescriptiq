# lib/ocr_utils.py
"""
Shared OCR image preprocessing for prescription photos.

Pipeline (in order):
  1. Upscale  — ensure >= 1400px wide for LLM vision
  2. Grayscale
  3. Denoise  — Non-local means, removes phone camera grain
  4. Normalize — linear contrast stretch (no CLAHE)
  5. Sharpen  — unsharp mask, crisps cursive letterforms
  6. Binarize — adaptive threshold, handles uneven lighting
  7. Deskew   — Hough-based tilt correction up to ±15°
  8. Morphological cleanup — light horizontal closing to reconnect cursive strokes
  9. Re-encode as PNG (no JPEG artifacts on B&W image)

Each step is best-effort. If anything fails, the original is returned.
Never raises.
"""
import base64
import logging
import numpy as np
from io import BytesIO
from PIL import Image

logger = logging.getLogger("prescriptiq.ocr_utils")

MIN_WIDTH = 1400


def preprocess_image_base64(image_b64: str) -> str:
    """Preprocess a base64 prescription image for Groq Vision."""
    try:
        import cv2

        # Decode
        raw = base64.b64decode(image_b64)
        img = np.array(Image.open(BytesIO(raw)).convert("RGB"))

        # 1. Upscale if too small
        h, w = img.shape[:2]
        if w < MIN_WIDTH:
            scale = MIN_WIDTH / w
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_LANCZOS4)

        # 2. Grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

        # 3. Denoise — preserves letter edges better than Gaussian
        gray = cv2.fastNlMeansDenoising(gray, h=10, templateWindowSize=7, searchWindowSize=21)

        # 4. Shadow removal — divide by blurred background to normalize lighting
        ksize = max(gray.shape[0] // 8, gray.shape[1] // 8)
        ksize = ksize + 1 if ksize % 2 == 0 else ksize
        ksize = max(ksize, 51)
        bg   = cv2.GaussianBlur(gray, (ksize, ksize), 0)
        gray = cv2.divide(gray, bg, scale=255.0)

        # 5. Linear contrast normalize (no CLAHE)
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)

        # 6. Sharpen — unsharp mask
        blurred = cv2.GaussianBlur(gray, (0, 0), sigmaX=2.0)
        gray    = cv2.addWeighted(gray, 1.5, blurred, -0.5, 0)

        # 7. Adaptive binarization
        binary = cv2.adaptiveThreshold(
            gray, 255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            21, 10
        )

        # 8. Deskew
        edges = cv2.Canny(binary, 50, 150, apertureSize=3)
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)
        if lines is not None:
            angles = [
                np.degrees(l[0][1]) - 90
                for l in lines[:30]
                if abs(np.degrees(l[0][1]) - 90) < 15
            ]
            if angles:
                angle = float(np.median(angles))
                if abs(angle) >= 0.3:
                    h, w = binary.shape
                    M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
                    binary = cv2.warpAffine(binary, M, (w, h),
                                            flags=cv2.INTER_LINEAR,
                                            borderMode=cv2.BORDER_REPLICATE)

        # 9. Morphological cleanup — reconnects broken cursive strokes
        inv = cv2.bitwise_not(binary)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 1))
        inv = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, kernel)
        binary = cv2.bitwise_not(inv)

        # Encode as PNG (no DCT artifacts on B&W)
        buf = BytesIO()
        Image.fromarray(binary).save(buf, format="PNG")
        result = base64.b64encode(buf.getvalue()).decode()

        logger.info(f"[OCRUtils] {w}x{h} -> {binary.shape[1]}x{binary.shape[0]}px")
        return result

    except ImportError:
        logger.warning("[OCRUtils] OpenCV not available — skipping preprocessing")
        return image_b64
    except Exception as e:
        logger.warning(f"[OCRUtils] Preprocessing failed ({e}) — using original image")
        return image_b64


def confidence_reason_from_medicine(m: dict) -> str | None:
    return m.get("confidence_reason") or None
