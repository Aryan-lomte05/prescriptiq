# lib/ocr_utils.py
"""
Minimal, safe image preparation for the vision model.

Vision LLMs read natural colour photos best — binarizing or sharpening a
phone photo destroys faint ink. So we only:
  1. fix phone rotation (EXIF),
  2. shrink to at most 1600 px on the long side,
  3. re-encode as JPEG (small upload, fits Groq's base64 limit).
Everything happens in memory; nothing is written to disk.
"""
from __future__ import annotations

import base64
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1600
MAX_INPUT_BYTES = 12 * 1024 * 1024


class BadImage(ValueError):
    pass


def prepare_image_base64(image_b64: str) -> str:
    """Returns base64 JPEG ready for the vision model. Raises BadImage on garbage input."""
    if "," in image_b64[:100] and image_b64.lstrip().startswith("data:"):
        image_b64 = image_b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(image_b64, validate=False)
    except Exception as e:
        raise BadImage("Not valid base64") from e
    if len(raw) > MAX_INPUT_BYTES:
        raise BadImage("Image is too large (max 12 MB)")
    try:
        img = Image.open(BytesIO(raw))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError) as e:
        raise BadImage("Could not open image") from e
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()
