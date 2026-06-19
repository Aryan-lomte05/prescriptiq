# lib/ocr_utils.py
"""
Shared OCR image preprocessing utilities.

Extracted from routers/ocr.py so that both the OCR HTTP endpoint
and the WhatsApp webhook can apply the same preprocessing pipeline
without circular imports.

Pipeline (FR-01g):
  1. CLAHE contrast enhancement  — improves faded ink
  2. Otsu binarization           — noise removal
  3. Deskew via Hough transform  — corrects scan tilt up to ±10°
  4. Re-encode as JPEG base64

All steps are best-effort: if any step fails, the original image
is returned unchanged. This function NEVER raises.
"""
import base64
import logging
import numpy as np
from io import BytesIO
from PIL import Image

logger = logging.getLogger("prescriptiq.ocr_utils")


def _deskew(binary_img: np.ndarray) -> np.ndarray:
    """
    Deskews a binary image using the Hough line transform.
    Corrects rotation angles within ±10 degrees.
    Returns the corrected image, or the original if no correction needed.
    """
    try:
        import cv2

        edges = cv2.Canny(binary_img, 50, 150, apertureSize=3)
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

        if lines is None or len(lines) == 0:
            return binary_img

        angles = []
        for line in lines[:20]:
            rho, theta = line[0]
            angle_deg = np.degrees(theta) - 90
            if abs(angle_deg) < 10:
                angles.append(angle_deg)

        if not angles:
            return binary_img

        median_angle = float(np.median(angles))
        if abs(median_angle) < 0.5:
            return binary_img

        h, w = binary_img.shape
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        rotated = cv2.warpAffine(
            binary_img, M, (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE
        )
        logger.debug(f"[OCRUtils] Deskewed by {median_angle:.2f}°")
        return rotated

    except Exception:
        return binary_img


def preprocess_image_base64(image_b64: str) -> str:
    """
    Applies CLAHE → Otsu binarization → deskew to a base64-encoded image.

    Returns a base64-encoded JPEG of the preprocessed image.
    If preprocessing fails for any reason, returns the original image unchanged.
    Never raises.

    Args:
        image_b64: Base64-encoded image (JPEG or PNG)

    Returns:
        Base64-encoded JPEG string ready for Groq Vision
    """
    try:
        import cv2

        img_bytes = base64.b64decode(image_b64)
        pil_img = Image.open(BytesIO(img_bytes)).convert("RGB")
        img_np = np.array(pil_img)

        # Grayscale
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

        # 1. CLAHE contrast enhancement
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        # 2. Otsu binarization
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # 3. Deskew
        deskewed = _deskew(binary)

        # Re-encode to JPEG base64
        pil_out = Image.fromarray(deskewed)
        buffer = BytesIO()
        pil_out.save(buffer, format="JPEG", quality=95)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    except ImportError:
        logger.warning("[OCRUtils] OpenCV not available — skipping preprocessing")
        return image_b64
    except Exception as e:
        logger.warning(f"[OCRUtils] Preprocessing failed ({e}) — using original image")
        return image_b64
