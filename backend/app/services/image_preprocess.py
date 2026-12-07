"""Safe in-memory invoice image preprocessing before AI OCR extraction."""

from __future__ import annotations

import io
import logging

from PIL import Image, ImageEnhance, ImageOps

logger = logging.getLogger(__name__)


def preprocess_invoice_image(image_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """Normalize orientation, contrast, and sharpness for clearer OCR without altering stored files.

    Returns (processed_bytes, output_mime_type). Falls back cleanly to original bytes for
    non-raster inputs (e.g. PDF) or unreadable/minimal synthetic payloads.
    """
    if not image_bytes or len(image_bytes) < 64:
        return image_bytes, mime_type
    norm_mime = (mime_type or "").lower()
    if not norm_mime.startswith("image/"):
        return image_bytes, mime_type

    try:
        with Image.open(io.BytesIO(image_bytes)) as src:
            img = ImageOps.exif_transpose(src)
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            # Skip contrast/sharpness adjustment on tiny 1x1 test fixtures
            if img.width >= 32 and img.height >= 32:
                img = ImageOps.autocontrast(img, cutoff=0.5)
                img = ImageEnhance.Sharpness(img).enhance(1.15)

            out = io.BytesIO()
            img.save(out, format="PNG", optimize=True)
            return out.getvalue(), "image/png"
    except Exception as exc:
        logger.debug("Skipping image preprocessing (%s); using original bytes.", type(exc).__name__)
        return image_bytes, mime_type
