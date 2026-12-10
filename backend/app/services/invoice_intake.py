"""Secure invoice image validation, SHA-256 deduplication, and vault storage."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Invoice, InvoiceStatus
from app.services.storage import LocalStorageBackend, StorageBackend, get_storage_backend
from app.services.subscription_service import (
    enforce_invoice_upload_quota,
    increment_invoice_usage,
)

_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_PDF_MAGIC = b"%PDF-"
_MIME_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
_CHUNK_SIZE = 256 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 10_000


def _validate_pdf_bytes(raw_bytes: bytes) -> str:
    if len(raw_bytes) < 32 or b"%%EOF" not in raw_bytes[-2048:]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded PDF is truncated or corrupted.",
        )
    lowered = raw_bytes.lower()
    if (
        b"/javascript" in lowered
        or b"/launch" in lowered
        or re.search(rb"/js(?:\s|\(|<|\[|/)", lowered) is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="PDF files containing active scripts or launch actions are not allowed.",
        )
    return "application/pdf"


def detect_valid_image_mime(raw_bytes: bytes) -> str:
    """Validate binary magic bytes, safe dimensions/structure for JPEG, PNG, WEBP, or PDF."""
    if raw_bytes.startswith(_PDF_MAGIC):
        return _validate_pdf_bytes(raw_bytes)

    if raw_bytes.startswith(_JPEG_MAGIC):
        expected_mime = "image/jpeg"
        expected_formats = {"JPEG", "MPO"}
    elif raw_bytes.startswith(_PNG_MAGIC):
        expected_mime = "image/png"
        expected_formats = {"PNG"}
    elif raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP":
        expected_mime = "image/webp"
        expected_formats = {"WEBP"}
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported file format. Only valid JPEG, PNG, WEBP, and PDF invoices are allowed.",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
            if (
                width <= 0
                or height <= 0
                or width > MAX_IMAGE_DIMENSION
                or height > MAX_IMAGE_DIMENSION
                or (width * height) > MAX_IMAGE_PIXELS
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Invoice image dimensions exceed safe processing limits.",
                )
            img.verify()
        if fmt not in expected_formats:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Image binary contents do not match JPEG, PNG, or WEBP format.",
            )
    except HTTPException:
        raise
    except Image.DecompressionBombError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invoice image dimensions exceed safe decompression limits.",
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is corrupted or unreadable as an image.",
        ) from exc

    return expected_mime


async def read_and_validate_upload(
    upload: UploadFile,
    *,
    max_size_mb: int,
) -> Tuple[bytes, str]:
    """Read upload stream safely with bounded size limit and image validation."""
    max_bytes = max_size_mb * 1024 * 1024
    chunks = []
    total_read = 0

    while True:
        chunk = await upload.read(_CHUNK_SIZE)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Invoice image exceeds maximum size limit of {max_size_mb} MB.",
            )
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is empty.",
        )

    mime_type = detect_valid_image_mime(raw_bytes)
    if mime_type != "application/pdf":
        raw_bytes = sanitize_and_reencode_image(raw_bytes, mime_type)
    return raw_bytes, mime_type


def sanitize_and_reencode_image(raw_bytes: bytes, mime_type: str) -> bytes:
    """Re-encode uploaded images through Pillow to strip EXIF/metadata and trailing polyglot bytes."""
    fmt_map = {
        "image/jpeg": "JPEG",
        "image/png": "PNG",
        "image/webp": "WEBP",
    }
    target_fmt = fmt_map.get(mime_type)
    if target_fmt is None:
        return raw_bytes

    with Image.open(io.BytesIO(raw_bytes)) as src:
        img = ImageOps.exif_transpose(src)
        if target_fmt == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif target_fmt in ("PNG", "WEBP") and img.mode not in ("RGB", "RGBA", "L", "LA"):
            img = img.convert("RGBA")

        clean_buf = io.BytesIO()
        save_kwargs = {"quality": 92} if target_fmt in ("JPEG", "WEBP") else {"optimize": True}
        img.save(clean_buf, format=target_fmt, **save_kwargs)
        return clean_buf.getvalue()


def compute_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def resolve_stored_image_path(storage_dir: Path, relative_filename: str) -> Path:
    """Resolve stored invoice path ensuring strict directory containment."""
    base = storage_dir.resolve()
    candidate = (base / Path(relative_filename).name).resolve()
    if not candidate.is_relative_to(base):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid invoice image path.",
        )
    return candidate


def ingest_invoice_bytes(
    db: Session,
    *,
    storage_dir: Path,
    raw_bytes: bytes,
    mime_type: str,
    source: str = "WEB",
    source_ref: Optional[str] = None,
    store_id: Optional[int] = None,
    storage_backend: Optional[StorageBackend] = None,
) -> Invoice:
    """Persist validated invoice image and insert a QUEUED Invoice row."""
    image_hash = compute_sha256(raw_bytes)
    dup_filters = [
        Invoice.image_sha256 == image_hash,
        Invoice.status != InvoiceStatus.REJECTED,
    ]
    if store_id is not None:
        dup_filters.append(Invoice.store_id == store_id)
    existing = db.scalar(select(Invoice).where(*dup_filters))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate invoice image: already uploaded as {existing.invoice_uid}.",
        )

    enforce_invoice_upload_quota(db, store_id, len(raw_bytes))

    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    invoice_uid = f"INV-{date_part}-{uuid.uuid4().hex[:8].upper()}"
    ext = _MIME_TO_EXT.get(mime_type, ".jpg")
    filename = f"{invoice_uid}{ext}"

    if storage_backend is not None:
        backend = storage_backend
    elif get_settings().storage_backend.strip().lower() == "s3":
        backend = get_storage_backend()
    else:
        backend = LocalStorageBackend(storage_dir)
    backend.put_bytes(filename, raw_bytes, content_type=mime_type)

    invoice = Invoice(
        store_id=store_id,
        invoice_uid=invoice_uid,
        source=source,
        source_ref=source_ref,
        image_path=filename,
        image_sha256=image_hash,
        mime_type=mime_type,
        file_size_bytes=len(raw_bytes),
        status=InvoiceStatus.QUEUED,
        currency="INR",
    )
    try:
        db.add(invoice)
        increment_invoice_usage(db, store_id)
        db.commit()
        db.refresh(invoice)
        return invoice
    except IntegrityError as exc:
        db.rollback()
        backend.delete(filename)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate invoice image detected.",
        ) from exc
    except Exception:
        db.rollback()
        backend.delete(filename)
        raise
