# lib/ocr_utils.py
"""
Shared OCR image preprocessing utilities.

Extracted from routers/ocr.py so that both the OCR HTTP endpoint
and the WhatsApp webhook can apply the same preprocessing pipeline
without circular imports.

Pipeline (enhanced for handwritten Indian prescription OCR):
  1. Upscale to minimum 1400px width  — LLMs need resolution to read cursive
  2. Denoise (Non-local means)        — removes phone camera grain
  3. Shadow removal / paper normalize — fixes uneven lighting from handheld photos
  4. CLAHE contrast enhancement       — brings up faded ink
  5. Sharpening (Unsharp mask)        — crisps up letterforms, especially cursive
  6. Adaptive binarization            — handles uneven backgrounds better than Otsu
  7. Deskew via Hough transform       — corrects scan tilt up to ±15°
  8. Final upscale if still small     — ensures Groq gets ≥1400px wide
  9. Re-encode as high-quality JPEG

All steps are best-effort: if any step fails, the original image
is returned unchanged. This function NEVER raises.

Why this beats a second model:
  The LLM (Groq Vision / Llama-4-Scout) is already trained on medical text.
  The bottleneck is image quality reaching the model, not the model itself.
  These preprocessing steps fix the 6 most common failure modes in
  handheld prescription photos.
"""
import base64
import logging
import numpy as np
from io import BytesIO
from PIL import Image, ImageFilter

logger = logging.getLogger("prescriptiq.ocr_utils")

# Target minimum width for LLM vision input
MIN_WIDTH_PX = 1400
# CLAHE parameters — tuned for handwritten text
CLAHE_CLIP  = 3.0     # higher = more aggressive contrast
CLAHE_GRID  = (8, 8)
# Adaptive threshold block size (must be odd)
ADAPTIVE_BLOCK = 21
ADAPTIVE_C     = 10   # constant subtracted from mean


def _upscale_if_small(img_np: np.ndarray, min_width: int = MIN_WIDTH_PX) -> np.ndarray:
    """
    Upscales image to at least min_width pixels wide using Lanczos interpolation.
    Lanczos preserves fine details (letterforms) better than bilinear.
    """
    try:
        import cv2
        h, w = img_np.shape[:2]
        if w >= min_width:
            return img_np
        scale = min_width / w
        new_w = int(w * scale)
        new_h = int(h * scale)
        upscaled = cv2.resize(img_np, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)
        logger.debug(f"[OCRUtils] Upscaled {w}x{h} → {new_w}x{new_h}")
        return upscaled
    except Exception:
        return img_np


def _remove_shadow(gray: np.ndarray) -> np.ndarray:
    """
    Normalizes uneven background lighting (phone shadows, paper yellowing).
    
    Method: divide by a heavily blurred version of itself.
    This removes low-frequency illumination variation while preserving
    high-frequency ink detail — exactly what we need for handwriting.
    """
    try:
        import cv2
        # Large blur kernel approximates the background illumination
        kernel_size = max(gray.shape[0] // 8, gray.shape[1] // 8)
        if kernel_size % 2 == 0:
            kernel_size += 1
        kernel_size = max(kernel_size, 51)
        bg = cv2.GaussianBlur(gray, (kernel_size, kernel_size), 0)
        # Normalize: divide signal by background, scale to 0-255
        normalized = cv2.divide(gray, bg, scale=255.0)
        return normalized
    except Exception:
        return gray


def _denoise(gray: np.ndarray) -> np.ndarray:
    """
    Removes phone camera noise using Non-local Means Denoising.
    Preserves edges (letter boundaries) better than Gaussian blur.
    h=10 is tuned for typical prescription photo noise levels.
    """
    try:
        import cv2
        return cv2.fastNlMeansDenoising(gray, h=10, templateWindowSize=7, searchWindowSize=21)
    except Exception:
        return gray


def _sharpen(gray: np.ndarray) -> np.ndarray:
    """
    Unsharp masking — sharpens letterforms without amplifying noise.
    Critical for cursive handwriting where letterforms blend together.
    """
    try:
        import cv2
        blurred = cv2.GaussianBlur(gray, (0, 0), sigmaX=2.0)
        # addWeighted: result = 1.5*original - 0.5*blurred
        sharpened = cv2.addWeighted(gray, 1.5, blurred, -0.5, 0)
        return sharpened
    except Exception:
        return gray


def _adaptive_threshold(gray: np.ndarray) -> np.ndarray:
    """
    Adaptive thresholding — handles uneven lighting across the prescription.
    Better than Otsu for prescriptions where one half is darker than the other
    (common in handheld photos with ambient light from one side).
    """
    try:
        import cv2
        binary = cv2.adaptiveThreshold(
            gray, 255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            ADAPTIVE_BLOCK,
            ADAPTIVE_C
        )
        return binary
    except Exception:
        # Fallback: Otsu
        try:
            import cv2
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            return binary
        except Exception:
            return gray


def _deskew(binary_img: np.ndarray) -> np.ndarray:
    """
    Deskews a binary image using the Hough line transform.
    Corrects rotation angles within ±15 degrees.
    Returns the corrected image, or the original if no correction needed.
    """
    try:
        import cv2

        edges = cv2.Canny(binary_img, 50, 150, apertureSize=3)
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

        if lines is None or len(lines) == 0:
            return binary_img

        angles = []
        for line in lines[:30]:  # use more lines for better angle estimate
            rho, theta = line[0]
            angle_deg = np.degrees(theta) - 90
            if abs(angle_deg) < 15:  # expanded to ±15°
                angles.append(angle_deg)

        if not angles:
            return binary_img

        median_angle = float(np.median(angles))
        if abs(median_angle) < 0.3:  # tighter skip threshold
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


def _morphological_cleanup(binary: np.ndarray) -> np.ndarray:
    """
    Light morphological closing to reconnect broken cursive letterforms.
    Uses a tiny horizontal kernel — closes gaps within letters
    without merging adjacent words.
    """
    try:
        import cv2
        # Invert so text is white (closing works on white regions)
        inv = cv2.bitwise_not(binary)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 1))
        closed = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, kernel)
        return cv2.bitwise_not(closed)
    except Exception:
        return binary


def preprocess_image_base64(image_b64: str) -> str:
    """
    Full 8-step preprocessing pipeline for prescription images.

    Designed specifically for:
    - Handheld phone photos of handwritten Indian prescriptions
    - Low-contrast ink on cheap paper
    - Uneven lighting, shadows
    - Small images (< 800px from WhatsApp compression)
    - Cursive handwriting with connected letterforms

    Returns a base64-encoded JPEG of the preprocessed image.
    If preprocessing fails for any reason, returns the original.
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

        original_shape = img_np.shape
        logger.debug(f"[OCRUtils] Input image: {original_shape[1]}x{original_shape[0]}px")

        # Step 1: Upscale if too small (LLMs need resolution to read cursive)
        img_np = _upscale_if_small(img_np)

        # Step 2: Convert to grayscale
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

        # Step 3: Shadow removal / paper normalization
        gray = _remove_shadow(gray)

        # Step 4: Denoise
        gray = _denoise(gray)

        # Step 5: CLAHE contrast enhancement
        clahe = cv2.createCLAHE(clipLimit=CLAHE_CLIP, tileGridSize=CLAHE_GRID)
        gray = clahe.apply(gray)

        # Step 6: Sharpening (unsharp mask)
        gray = _sharpen(gray)

        # Step 7: Adaptive binarization
        binary = _adaptive_threshold(gray)

        # Step 8: Deskew
        binary = _deskew(binary)

        # Step 9: Morphological cleanup for cursive reconnection
        binary = _morphological_cleanup(binary)

        # Step 10: Final upscale if still too small (can happen with tiny inputs)
        if binary.shape[1] < MIN_WIDTH_PX:
            binary = _upscale_if_small(binary)

        # Re-encode as PNG (not JPEG) — binary images must not be JPEG-compressed
        # JPEG on a B&W binary image reintroduces DCT compression artifacts that
        # hurt letter-boundary clarity for the vision model (Bug C fix)
        pil_out = Image.fromarray(binary)
        buffer = BytesIO()
        pil_out.save(buffer, format="PNG")

        # Encode to base64 — note: we update the MIME hint in the caller (groq_client) if needed
        result_b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

        logger.info(
            f"[OCRUtils] Preprocessed: {original_shape[1]}x{original_shape[0]} "
            f"→ {binary.shape[1]}x{binary.shape[0]}px"
        )
        return result_b64

    except ImportError:
        logger.warning("[OCRUtils] OpenCV not available — skipping preprocessing")
        return image_b64
    except Exception as e:
        logger.warning(f"[OCRUtils] Preprocessing failed ({e}) — using original image")
        return image_b64


# ---------------------------------------------------------------------------
# Also wire confidence_reason into OCR response in ocr.py
# ---------------------------------------------------------------------------

def confidence_reason_from_medicine(m: dict) -> str | None:
    """Extract confidence_reason if present in Groq OCR output."""
    return m.get("confidence_reason") or None
