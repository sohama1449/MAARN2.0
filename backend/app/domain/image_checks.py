"""Safe image validation and preprocessing (Pillow + OpenCV).

Pixel statistics computed here are *image quality* checks (blur, exposure,
resolution). They are never presented as disease classification.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_IMAGE_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAX_PIXELS = 40_000_000

Image.MAX_IMAGE_PIXELS = MAX_PIXELS  # decompression-bomb protection


class ImageValidationError(ValueError):
    pass


def validate_image(data: bytes, max_bytes: int) -> tuple[str, tuple[int, int]]:
    """Validate bytes are a real JPEG/PNG/WEBP image. Returns (mime, (w, h))."""
    if not data:
        raise ImageValidationError("Empty file")
    if len(data) > max_bytes:
        raise ImageValidationError(f"Image exceeds the {max_bytes // (1024 * 1024)} MB limit")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            probe.verify()
        with Image.open(io.BytesIO(data)) as img:
            size = img.size
            img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ImageValidationError("File is not a valid image") from exc
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise ImageValidationError("Only JPEG, PNG and WEBP images are accepted")
    if size[0] * size[1] > MAX_PIXELS:
        raise ImageValidationError("Image resolution is too large")
    return ALLOWED_IMAGE_FORMATS[fmt], size


def sanitize_image(data: bytes, max_side: int = 2048) -> bytes:
    """Re-encode as JPEG: strips EXIF/metadata (including GPS) and embedded payloads."""
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=88, optimize=True)
        return out.getvalue()


def quality_report(data: bytes) -> dict:
    """Image-quality checks to tell the farmer whether a photo is usable for screening."""
    import cv2

    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ImageValidationError("Image could not be decoded")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    h, w = gray.shape
    issues = []
    if blur < 60:
        issues.append("Image appears blurry; retake with the affected leaf in focus.")
    if brightness < 50:
        issues.append("Image is very dark; take the photo in daylight.")
    elif brightness > 215:
        issues.append("Image is over-exposed; avoid direct glare.")
    if min(h, w) < 300:
        issues.append("Image resolution is low; move closer to the affected area.")
    return {
        "width": int(w),
        "height": int(h),
        "sharpness_score": round(blur, 1),
        "mean_brightness": round(brightness, 1),
        "usable": not issues,
        "issues": issues,
        "note": "These are photo-quality checks only, not a disease classification.",
    }
