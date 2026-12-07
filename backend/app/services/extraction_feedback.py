"""Field-level AI extraction vs human-verified correction tracking."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExtractionFeedback, Invoice
from app.providers.ai.base import decimal_to_paise
from app.services.sku_matcher import normalize_supplier_name


def _norm_str(val: Optional[str]) -> str:
    return " ".join((val or "").strip().lower().split())


def record_extraction_feedback(db: Session, invoice: Invoice) -> Optional[ExtractionFeedback]:
    """Compare AI-extracted fields against final approved invoice values and store telemetry."""
    if not invoice.raw_ai_json:
        return None
    try:
        raw: Dict[str, Any] = json.loads(invoice.raw_ai_json)
    except Exception:
        return None

    corrections: List[str] = []

    ai_supplier = _norm_str(raw.get("supplier_name"))
    final_supplier_raw = invoice.supplier.name if invoice.supplier else invoice.extracted_supplier_name
    final_supplier = _norm_str(final_supplier_raw)
    supplier_corrected = bool(final_supplier and ai_supplier != final_supplier)
    if supplier_corrected:
        corrections.append("supplier_name")

    ai_inv_no = _norm_str(raw.get("invoice_number"))
    final_inv_no = _norm_str(invoice.invoice_number)
    inv_no_corrected = ai_inv_no != final_inv_no
    if inv_no_corrected:
        corrections.append("invoice_number")

    ai_date = str(raw.get("invoice_date") or "").strip()
    final_date = invoice.invoice_date.isoformat() if invoice.invoice_date else ""
    date_corrected = ai_date != final_date
    if date_corrected:
        corrections.append("invoice_date")

    raw_total = raw.get("total_amount")
    try:
        ai_total_paise = decimal_to_paise(Decimal(str(raw_total))) if raw_total is not None else None
    except Exception:
        ai_total_paise = None
    total_corrected = (ai_total_paise or 0) != (invoice.total_paise or 0)
    if total_corrected:
        corrections.append("total_amount")

    total_lines = len(invoice.lines)
    corrected_lines = 0
    for line in invoice.lines:
        line_edited = False
        if line.raw_quantity is not None and line.verified_quantity is not None:
            if Decimal(line.raw_quantity) != Decimal(line.verified_quantity):
                line_edited = True
        elif line.raw_quantity != line.verified_quantity:
            line_edited = True

        if _norm_str(line.raw_unit) != _norm_str(line.verified_unit):
            line_edited = True

        if line.raw_line_total_paise != line.verified_line_total_paise:
            line_edited = True

        if line_edited:
            corrected_lines += 1
            corrections.append(f"line_{line.line_number}")

    total_checks = 4 + total_lines
    total_edits = (
        int(supplier_corrected)
        + int(inv_no_corrected)
        + int(date_corrected)
        + int(total_corrected)
        + corrected_lines
    )
    accuracy = round(((total_checks - total_edits) / max(1, total_checks)) * 100.0, 2)

    norm_supplier = normalize_supplier_name(final_supplier_raw or "") or None
    existing = db.scalar(
        select(ExtractionFeedback).where(ExtractionFeedback.invoice_id == invoice.id)
    )
    if existing is None:
        existing = ExtractionFeedback(invoice_id=invoice.id, store_id=invoice.store_id)
        db.add(existing)

    existing.store_id = invoice.store_id
    existing.supplier_name_normalized = norm_supplier
    existing.supplier_corrected = supplier_corrected
    existing.invoice_number_corrected = inv_no_corrected
    existing.invoice_date_corrected = date_corrected
    existing.total_amount_corrected = total_corrected
    existing.total_lines = total_lines
    existing.corrected_lines_count = corrected_lines
    existing.accuracy_score_pct = Decimal(str(accuracy))
    existing.corrections_json = json.dumps(corrections)
    db.flush()
    return existing
