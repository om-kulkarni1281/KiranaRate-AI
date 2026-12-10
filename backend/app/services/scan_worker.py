"""Background invoice scanning worker with atomic claiming, retries, and recovery."""

from __future__ import annotations

import json
import logging
import random
import re
import time
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.metrics import runtime_metrics
from app.models import Invoice, InvoiceLine, InvoiceStatus, Product, Supplier
from app.providers.ai import ExtractionError, InvoiceExtractor, decimal_to_paise
from app.services.image_preprocess import preprocess_invoice_image
from app.services.invoice_intake import resolve_stored_image_path
from app.services.storage import LocalStorageBackend, get_storage_backend
from app.services.sku_matcher import (
    build_sku_memory_lookup,
    normalize_supplier_name,
    suggest_product_match,
)

logger = logging.getLogger(__name__)

_PATH_SCRUB_RE = re.compile(r"(?:[a-zA-Z]:\\[^\s]+)|(?:/[^\s]+/[^\s]+)")
_SECRET_SCRUB_RE = re.compile(r"(AIza[0-9A-Za-z_-]{20,}|[?&]key=[^&\s]+)")


def sanitize_scan_error(message: str) -> str:
    cleaned = _PATH_SCRUB_RE.sub("[redacted-path]", message or "Scan failed.")
    cleaned = _SECRET_SCRUB_RE.sub("[redacted-key]", cleaned)
    return cleaned[:400]


def recover_interrupted_scans(db: Session) -> int:
    """Reset any stale SCANNING invoices back to QUEUED on application startup."""
    result = db.execute(
        update(Invoice)
        .where(Invoice.status == InvoiceStatus.SCANNING)
        .values(status=InvoiceStatus.QUEUED)
    )
    db.commit()
    return int(result.rowcount or 0)


def claim_invoice_for_scan(db: Session, invoice_id: int) -> bool:
    """Atomically transition QUEUED -> SCANNING so duplicate workers cannot double-scan."""
    result = db.execute(
        update(Invoice)
        .where(Invoice.id == invoice_id, Invoice.status == InvoiceStatus.QUEUED)
        .values(status=InvoiceStatus.SCANNING, error_message=None)
    )
    db.commit()
    return (result.rowcount or 0) == 1


def _compute_retry_sleep(
    *,
    attempt: int,
    base_delay_seconds: float,
    max_delay_seconds: float,
    retry_after_seconds: Optional[float] = None,
) -> float:
    """Compute bounded exponential backoff with jitter, respecting Retry-After when provided."""
    cap = max(0.0, float(max_delay_seconds))
    if retry_after_seconds is not None and retry_after_seconds > 0:
        return min(cap, float(retry_after_seconds))
    if base_delay_seconds <= 0:
        return 0.0
    exp = float(base_delay_seconds) * (2 ** max(0, attempt - 1))
    jitter = random.uniform(0.0, min(0.5, exp * 0.25))
    return min(cap, exp + jitter)


def scan_invoice_by_id(
    *,
    session_factory: sessionmaker[Session],
    storage_dir: Path,
    extractor: InvoiceExtractor,
    invoice_id: int,
    max_attempts: int = 3,
    retry_delay_seconds: float = 0.5,
    max_retry_delay_seconds: float = 15.0,
) -> InvoiceStatus:
    """Execute AI extraction for one queued invoice with safe error recovery."""
    # Step 1: Atomic claim & read image metadata
    with session_factory() as db:
        if not claim_invoice_for_scan(db, invoice_id):
            existing = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
            return existing.status if existing else InvoiceStatus.SCAN_FAILED

        invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
        if invoice is None:
            return InvoiceStatus.SCAN_FAILED
        image_rel_path = invoice.image_path
        mime_type = invoice.mime_type

    # Step 2: Read image & invoke AI provider OUTSIDE database transaction
    try:
        cfg = get_settings()
        if cfg.storage_backend.strip().lower() == "s3":
            image_bytes = get_storage_backend(cfg).get_bytes(image_rel_path)
        else:
            image_bytes = LocalStorageBackend(storage_dir).get_bytes(image_rel_path)
    except Exception as exc:
        logger.warning("Invoice %s image read failure: %s", invoice_id, exc)
        with session_factory() as db:
            inv = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
            if inv:
                inv.status = InvoiceStatus.SCAN_FAILED
                inv.retry_count += 1
                inv.error_message = "Stored invoice image could not be read."
                db.commit()
        return InvoiceStatus.SCAN_FAILED

    extracted = None
    last_error: Optional[str] = None
    attempts_used = 0
    processed_bytes, processed_mime = preprocess_invoice_image(image_bytes, mime_type)

    for attempt in range(1, max_attempts + 1):
        attempts_used = attempt
        t0 = time.perf_counter()
        try:
            extracted = extractor.extract(processed_bytes, processed_mime)
            runtime_metrics.record_ai_call(
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                success=True,
            )
            break
        except ExtractionError as exc:
            last_error = sanitize_scan_error(str(exc))
            runtime_metrics.record_ai_call(
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                success=False,
                error_summary=last_error,
            )
            if not exc.retryable or attempt >= max_attempts:
                logger.warning(
                    "Invoice %s scan failed (attempt %s/%s, retryable=%s): %s",
                    invoice_id,
                    attempt,
                    max_attempts,
                    exc.retryable,
                    last_error,
                )
                break
            delay = _compute_retry_sleep(
                attempt=attempt,
                base_delay_seconds=retry_delay_seconds,
                max_delay_seconds=max_retry_delay_seconds,
                retry_after_seconds=exc.retry_after_seconds,
            )
            logger.info(
                "Invoice %s temporary scan error on attempt %s/%s; retrying in %.2fs: %s",
                invoice_id,
                attempt,
                max_attempts,
                delay,
                last_error,
            )
            if delay > 0:
                time.sleep(delay)
        except Exception as exc:
            last_error = sanitize_scan_error(str(exc))
            logger.warning(
                "Invoice %s unexpected scan error (attempt %s/%s, %s): %s",
                invoice_id,
                attempt,
                max_attempts,
                type(exc).__name__,
                last_error,
            )
            runtime_metrics.record_ai_call(
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                success=False,
                error_summary=last_error,
            )
            if attempt >= max_attempts:
                break
            delay = _compute_retry_sleep(
                attempt=attempt,
                base_delay_seconds=retry_delay_seconds,
                max_delay_seconds=max_retry_delay_seconds,
            )
            if delay > 0:
                time.sleep(delay)

    # Step 3: Commit extraction output (PENDING_REVIEW) or SCAN_FAILED atomically
    with session_factory() as db:
        invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
        if invoice is None:
            return InvoiceStatus.SCAN_FAILED

        if extracted is None:
            invoice.status = InvoiceStatus.SCAN_FAILED
            invoice.retry_count += attempts_used
            invoice.error_message = last_error or "AI extraction failed."
            db.commit()
            return InvoiceStatus.SCAN_FAILED

        matched_supplier_id: Optional[int] = None
        if extracted.supplier_name:
            norm_sup = normalize_supplier_name(extracted.supplier_name)
            sup_stmt = select(Supplier).where(Supplier.normalized_name == norm_sup)
            if invoice.store_id is not None:
                sup_stmt = sup_stmt.where(Supplier.store_id == invoice.store_id)
            sup = db.scalar(sup_stmt)
            if sup:
                matched_supplier_id = sup.id

        prod_stmt = select(Product).where(Product.is_active.is_(True))
        if invoice.store_id is not None:
            prod_stmt = prod_stmt.where(Product.store_id == invoice.store_id)
        active_products = list(db.scalars(prod_stmt).all())
        supplier_memory, global_memory = build_sku_memory_lookup(
            db,
            supplier_id=matched_supplier_id,
            active_product_ids={p.id for p in active_products},
            store_id=invoice.store_id,
        )

        # Replace any prior draft lines on rescan
        db.execute(delete(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id))

        invoice.supplier_id = matched_supplier_id
        invoice.extracted_supplier_name = extracted.supplier_name
        invoice.invoice_number = extracted.invoice_number
        invoice.invoice_date = extracted.invoice_date
        invoice.currency = extracted.currency or "INR"
        invoice.subtotal_paise = decimal_to_paise(extracted.subtotal)
        invoice.tax_paise = decimal_to_paise(extracted.tax_amount)
        invoice.total_paise = decimal_to_paise(extracted.total_amount)
        invoice.tax_breakdown_json = (
            json.dumps(extracted.tax_breakdown) if extracted.tax_breakdown else None
        )
        invoice.raw_ai_json = extracted.model_dump_json()
        invoice.ai_input_tokens = extracted.ai_input_tokens
        invoice.ai_output_tokens = extracted.ai_output_tokens
        invoice.error_message = None
        # Strict rule: AI extraction ALWAYS enters human verification queue, never auto-approves
        invoice.status = InvoiceStatus.PENDING_REVIEW

        for idx, line in enumerate(extracted.lines, start=1):
            match = suggest_product_match(
                raw_name=line.product_name,
                raw_pack_size=line.pack_size,
                products=active_products,
                supplier_memory=supplier_memory,
                global_memory=global_memory,
            )
            matched_product_id = match[0].id if match else None
            rate_paise = decimal_to_paise(line.printed_rate)
            discount_paise = decimal_to_paise(line.discount)
            total_paise = decimal_to_paise(line.line_total)

            db.add(
                InvoiceLine(
                    invoice_id=invoice.id,
                    line_number=line.line_number or idx,
                    raw_product_name=line.product_name,
                    raw_brand=line.brand,
                    raw_pack_size=line.pack_size,
                    raw_quantity=line.quantity,
                    raw_unit=line.unit,
                    raw_rate_paise=rate_paise,
                    raw_discount_paise=discount_paise,
                    raw_line_total_paise=total_paise,
                    product_id=matched_product_id,
                    verified_quantity=line.quantity,
                    verified_unit=line.unit,
                    verified_line_total_paise=total_paise,
                    is_verified=False,
                )
            )

        db.commit()
        return InvoiceStatus.PENDING_REVIEW
