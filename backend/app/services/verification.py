"""Human invoice verification, rejection, and atomic approval/ledger-posting service."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import Invoice, InvoiceLine, InvoiceStatus, Product, Purchase, Supplier
from app.schemas.invoices import ProposedSkuCreateIn, RejectInvoiceRequest, ReviewUpdateRequest
from app.services.extraction_feedback import record_extraction_feedback
from app.services.sku_matcher import normalize_supplier_name
from app.services.unit_normalization import (
    IncompatibleUnitError,
    build_canonical_unit_key,
    normalize_product_name,
    normalize_purchase_for_product,
    normalize_unit_token,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_invoice_adjustments_paise(tax_breakdown_json: Optional[str]) -> int:
    """Extract invoice-level extra charges, freight, round-off, and discounts in paise."""
    if not tax_breakdown_json:
        return 0
    try:
        data = json.loads(tax_breakdown_json)
    except (TypeError, ValueError):
        return 0
    if not isinstance(data, dict):
        return 0

    def _to_paise(val: object) -> int:
        if val is None or val == "":
            return 0
        try:
            return int((Decimal(str(val)) * 100).quantize(Decimal("1")))
        except Exception:
            return 0

    extra = _to_paise(data.get("extra_charges")) + _to_paise(data.get("freight"))
    round_off = _to_paise(data.get("round_off"))
    discount = _to_paise(data.get("discount_total"))
    return extra + round_off - discount


def _allocate_tax_largest_remainder(line_totals: List[int], tax_paise: int) -> List[int]:
    """Distribute footer tax across verified line totals to the exact paisa."""
    if tax_paise <= 0 or not line_totals:
        return list(line_totals)
    subtotal = sum(line_totals)
    if subtotal <= 0:
        return list(line_totals)

    exact_shares = [(total * tax_paise) / subtotal for total in line_totals]
    floors = [int(share) for share in exact_shares]
    remainder = tax_paise - sum(floors)
    remainders = sorted(
        range(len(line_totals)),
        key=lambda i: (exact_shares[i] - floors[i], -i),
        reverse=True,
    )
    for idx in remainders[:remainder]:
        floors[idx] += 1
    return [line_totals[i] + floors[i] for i in range(len(line_totals))]


def _resolve_supplier(
    db: Session,
    *,
    supplier_id: Optional[int],
    supplier_name: Optional[str],
    create_if_missing: bool,
    store_id: Optional[int] = None,
) -> Optional[Supplier]:
    if supplier_id is not None:
        sup_stmt = select(Supplier).where(Supplier.id == supplier_id)
        if store_id is not None:
            sup_stmt = sup_stmt.where(Supplier.store_id == store_id)
        supplier = db.scalar(sup_stmt)
        if supplier is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Selected supplier (id={supplier_id}) does not exist.",
            )
        return supplier

    clean_name = (supplier_name or "").strip()
    if not clean_name:
        return None
    norm = normalize_supplier_name(clean_name)
    norm_stmt = select(Supplier).where(Supplier.normalized_name == norm)
    if store_id is not None:
        norm_stmt = norm_stmt.where(Supplier.store_id == store_id)
    existing = db.scalar(norm_stmt)
    if existing is not None:
        return existing
    if not create_if_missing:
        return None

    supplier = Supplier(store_id=store_id, name=clean_name, normalized_name=norm, is_active=True)
    db.add(supplier)
    db.flush()
    return supplier


def _apply_review_edits(
    db: Session,
    invoice: Invoice,
    payload: ReviewUpdateRequest,
    *,
    create_missing_supplier: bool,
) -> None:
    supplier_name_candidate = payload.supplier_name or invoice.extracted_supplier_name
    supplier = _resolve_supplier(
        db,
        supplier_id=payload.supplier_id,
        supplier_name=supplier_name_candidate,
        create_if_missing=create_missing_supplier,
        store_id=invoice.store_id,
    )
    if supplier is not None:
        invoice.supplier_id = supplier.id
        invoice.extracted_supplier_name = supplier.name
    elif payload.supplier_name is not None:
        invoice.supplier_id = None
        invoice.extracted_supplier_name = payload.supplier_name.strip() or None

    if payload.invoice_number is not None:
        invoice.invoice_number = payload.invoice_number.strip() or None
    if payload.invoice_date is not None:
        invoice.invoice_date = payload.invoice_date
    if payload.subtotal_paise is not None:
        invoice.subtotal_paise = payload.subtotal_paise
    if payload.tax_paise is not None:
        invoice.tax_paise = payload.tax_paise
    if payload.total_paise is not None:
        invoice.total_paise = payload.total_paise

    existing_by_id: Dict[int, InvoiceLine] = {ln.id: ln for ln in invoice.lines}
    kept_ids = set()

    for line_in in sorted(payload.lines, key=lambda l: l.line_number):
        if line_in.id is not None and line_in.id in existing_by_id:
            target = existing_by_id[line_in.id]
            kept_ids.add(target.id)
            target.line_number = line_in.line_number
            target.product_id = line_in.product_id
            target.verified_quantity = line_in.verified_quantity
            target.verified_unit = line_in.verified_unit.strip() if line_in.verified_unit else None
            target.verified_line_total_paise = line_in.verified_line_total_paise
            target.is_verified = line_in.is_verified
        else:
            raw_desc = (line_in.raw_product_name or "").strip() or "Manual Invoice Item"
            new_line = InvoiceLine(
                invoice_id=invoice.id,
                line_number=line_in.line_number,
                raw_product_name=raw_desc,
                product_id=line_in.product_id,
                verified_quantity=line_in.verified_quantity,
                verified_unit=line_in.verified_unit.strip() if line_in.verified_unit else None,
                verified_line_total_paise=line_in.verified_line_total_paise,
                is_verified=line_in.is_verified,
            )
            db.add(new_line)
            db.flush()
            kept_ids.add(new_line.id)

    for existing_id in list(existing_by_id.keys()):
        if existing_id not in kept_ids:
            db.execute(delete(InvoiceLine).where(InvoiceLine.id == existing_id))

    db.flush()
    db.expire(invoice, ["lines"])


def save_review_draft(db: Session, *, invoice_id: int, payload: ReviewUpdateRequest) -> Invoice:
    """Persist human corrections to a PENDING_REVIEW invoice without posting."""
    invoice = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.lines))
        .where(Invoice.id == invoice_id)
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    if invoice.status != InvoiceStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot edit invoice in status {invoice.status.value}.",
        )

    _apply_review_edits(db, invoice, payload, create_missing_supplier=False)
    db.commit()
    return db.scalar(
        select(Invoice)
        .options(
            selectinload(Invoice.supplier),
            selectinload(Invoice.lines).selectinload(InvoiceLine.product),
        )
        .where(Invoice.id == invoice_id)
    )  # type: ignore[return-value]


def reject_invoice(
    db: Session,
    *,
    invoice_id: int,
    user_id: int,
    payload: RejectInvoiceRequest,
) -> Invoice:
    """Mark a non-posted invoice as REJECTED with reason; never writes Purchases."""
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    if invoice.status in (InvoiceStatus.APPROVED, InvoiceStatus.POSTED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Posted or approved invoices cannot be rejected.",
        )
    if invoice.status == InvoiceStatus.REJECTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invoice has already been rejected.",
        )

    invoice.status = InvoiceStatus.REJECTED
    invoice.reviewed_by = user_id
    invoice.reviewed_at = _utc_now()
    invoice.rejection_reason = payload.reason.strip()
    db.commit()
    db.refresh(invoice)
    return invoice


def approve_and_post_invoice(
    db: Session,
    *,
    invoice_id: int,
    user_id: int,
    payload: Optional[ReviewUpdateRequest] = None,
) -> Invoice:
    """
    Validate extracted/edited invoice data, approve the invoice, and post verified
    line items to the Purchases ledger inside ONE atomic database transaction.
    Rolls back completely if any validation or database constraint fails.
    """
    try:
        invoice = db.scalar(
            select(Invoice)
            .options(selectinload(Invoice.lines))
            .where(Invoice.id == invoice_id)
        )
        if invoice is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

        if invoice.status != InvoiceStatus.PENDING_REVIEW:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invoice cannot be approved from status {invoice.status.value}.",
            )

        if payload is not None:
            _apply_review_edits(db, invoice, payload, create_missing_supplier=True)

        # Ensure supplier exists and is resolved
        if invoice.supplier_id is None:
            resolved_sup = _resolve_supplier(
                db,
                supplier_id=None,
                supplier_name=invoice.extracted_supplier_name,
                create_if_missing=True,
                store_id=invoice.store_id,
            )
            if resolved_sup is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Confirmed supplier is required before approval.",
                )
            invoice.supplier_id = resolved_sup.id
            invoice.extracted_supplier_name = resolved_sup.name

        if not (invoice.invoice_number or "").strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invoice number is required before approval.",
            )
        if invoice.invoice_date is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invoice date is required before approval.",
            )
        if invoice.total_paise is None or invoice.total_paise < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Valid invoice total is required before approval.",
            )

        # Proactive duplicate supplier bill check
        duplicate_bill = db.scalar(
            select(Invoice).where(
                Invoice.id != invoice.id,
                Invoice.supplier_id == invoice.supplier_id,
                Invoice.invoice_number == invoice.invoice_number,
                Invoice.invoice_date == invoice.invoice_date,
                Invoice.status.in_([InvoiceStatus.APPROVED, InvoiceStatus.POSTED]),
            )
        )
        if duplicate_bill is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate posted bill: {duplicate_bill.invoice_uid} already uses this supplier, invoice number, and date.",
            )

        lines = sorted(invoice.lines, key=lambda ln: ln.line_number)
        if not lines:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="At least one product line item is required for approval.",
            )

        product_ids = [ln.product_id for ln in lines if ln.product_id is not None]
        products_by_id: Dict[int, Product] = {
            p.id: p
            for p in db.scalars(select(Product).where(Product.id.in_(product_ids))).all()
        } if product_ids else {}

        create_sku_by_id: Dict[int, ProposedSkuCreateIn] = {}
        create_sku_by_num: Dict[int, ProposedSkuCreateIn] = {}
        if payload is not None:
            for p_ln in payload.lines:
                if p_ln.create_sku is not None and p_ln.product_id is None:
                    if p_ln.id is not None:
                        create_sku_by_id[p_ln.id] = p_ln.create_sku
                    create_sku_by_num[p_ln.line_number] = p_ln.create_sku

        line_totals_paise: List[int] = []
        validated_rows = []

        for ln in lines:
            if not ln.is_verified:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Line #{ln.line_number} must be marked verified before approval.",
                )
            if ln.product_id is None:
                spec = create_sku_by_id.get(ln.id) or create_sku_by_num.get(ln.line_number)
                if spec is not None:
                    clean_name = spec.name.strip()
                    norm_name = normalize_product_name(clean_name)
                    try:
                        canonical_key = build_canonical_unit_key(spec.pack_value, spec.pack_unit)
                        norm_pack_unit = normalize_unit_token(spec.pack_unit)
                    except IncompatibleUnitError as exc:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"Line #{ln.line_number}: {exc}",
                        ) from exc

                    dup_filters = [
                        Product.normalized_name == norm_name,
                        Product.canonical_unit_key == canonical_key,
                    ]
                    if invoice.store_id is not None:
                        dup_filters.append(Product.store_id == invoice.store_id)
                    existing_prod = db.scalar(select(Product).where(*dup_filters))
                    if existing_prod is not None:
                        product_obj = existing_prod
                    else:
                        raw_sku = (spec.sku_code or "").strip().upper()
                        if not raw_sku:
                            tokens = re.sub(r"[^A-Z0-9]+", "-", f"{clean_name} {spec.pack_size_label}".upper()).strip("-")
                            prefix = "-".join([t for t in tokens.split("-") if t][:3])[:24] or "SKU"
                            raw_sku = f"{prefix}-{uuid.uuid4().hex[:4].upper()}"
                        sku_dup_filters = [Product.sku_code == raw_sku]
                        if invoice.store_id is not None:
                            sku_dup_filters.append(Product.store_id == invoice.store_id)
                        if db.scalar(select(Product.id).where(*sku_dup_filters)) is not None:
                            raw_sku = f"{raw_sku[:26]}-{uuid.uuid4().hex[:4].upper()}"

                        product_obj = Product(
                            store_id=invoice.store_id,
                            sku_code=raw_sku,
                            name=clean_name,
                            normalized_name=norm_name,
                            brand=(spec.brand or "").strip() or None,
                            pack_size_label=spec.pack_size_label.strip(),
                            pack_value=spec.pack_value,
                            pack_unit=norm_pack_unit,
                            canonical_unit_key=canonical_key,
                            is_active=True,
                        )
                        db.add(product_obj)
                        db.flush()

                    ln.product_id = product_obj.id
                    products_by_id[product_obj.id] = product_obj

            if ln.product_id is None or ln.product_id not in products_by_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Line #{ln.line_number} must be matched to an active product SKU.",
                )
            product = products_by_id[ln.product_id]
            if not product.is_active:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Product {product.sku_code} on line #{ln.line_number} is inactive.",
                )
            if ln.verified_quantity is None or ln.verified_quantity <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Line #{ln.line_number} requires a positive quantity.",
                )
            if not (ln.verified_unit or "").strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Line #{ln.line_number} requires a unit.",
                )
            if ln.verified_line_total_paise is None or ln.verified_line_total_paise < 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Line #{ln.line_number} requires a valid non-negative total.",
                )
            line_totals_paise.append(ln.verified_line_total_paise)
            validated_rows.append((ln, product))

        lines_sum = sum(line_totals_paise)
        tax_paise = invoice.tax_paise or 0
        adj_paise = _parse_invoice_adjustments_paise(invoice.tax_breakdown_json)
        if lines_sum == invoice.total_paise:
            net_amounts = line_totals_paise
        elif tax_paise > 0 and (lines_sum + tax_paise) == invoice.total_paise:
            net_amounts = _allocate_tax_largest_remainder(line_totals_paise, tax_paise)
        elif adj_paise != 0 and (lines_sum + adj_paise) == invoice.total_paise:
            net_amounts = _allocate_tax_largest_remainder(line_totals_paise, adj_paise)
        elif (tax_paise != 0 or adj_paise != 0) and (
            lines_sum + tax_paise + adj_paise
        ) == invoice.total_paise:
            net_amounts = _allocate_tax_largest_remainder(
                line_totals_paise, tax_paise + adj_paise
            )
        else:
            diff_paise = invoice.total_paise - lines_sum
            diff_sign = "+" if diff_paise > 0 else "-"
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Line totals (₹{lines_sum / 100:.2f}) do not match invoice total "
                    f"(₹{invoice.total_paise / 100:.2f}, diff {diff_sign}₹{abs(diff_paise) / 100:.2f})."
                ),
            )

        # Atomic approval + Purchase ledger posting
        invoice.status = InvoiceStatus.APPROVED
        invoice.reviewed_by = user_id
        invoice.reviewed_at = _utc_now()
        db.flush()

        for (ln, product), net_paise in zip(validated_rows, net_amounts):
            qty = Decimal(ln.verified_quantity)  # type: ignore[arg-type]
            try:
                norm = normalize_purchase_for_product(
                    product=product,
                    verified_quantity=qty,
                    verified_unit=ln.verified_unit or "",
                    net_amount_paise=net_paise,
                )
            except IncompatibleUnitError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Line #{ln.line_number}: {exc}",
                ) from exc

            db.add(
                Purchase(
                    store_id=invoice.store_id,
                    invoice_id=invoice.id,
                    invoice_line_id=ln.id,
                    product_id=product.id,
                    supplier_id=invoice.supplier_id,
                    purchase_date=invoice.invoice_date,
                    quantity=qty,
                    unit=norm.canonical_unit,
                    normalized_quantity=norm.normalized_quantity,
                    net_amount_paise=net_paise,
                    normalized_unit_price_paise=norm.normalized_unit_price_paise,
                    canonical_unit_key=norm.canonical_unit_key,
                    is_comparable=norm.is_comparable,
                    exclusion_reason=norm.exclusion_reason,
                )
            )

        if invoice.due_date is None and invoice.supplier_id is not None:
            sup_obj = db.scalar(select(Supplier).where(Supplier.id == invoice.supplier_id))
            if sup_obj is not None and int(sup_obj.credit_days or 0) > 0:
                base_dt = invoice.invoice_date or datetime.now(timezone.utc).date()
                invoice.due_date = base_dt + timedelta(days=int(sup_obj.credit_days))
        invoice.status = InvoiceStatus.POSTED
        record_extraction_feedback(db, invoice)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate invoice or ledger posting conflict detected; transaction rolled back.",
        ) from exc
    except Exception:
        db.rollback()
        raise

    return db.scalar(
        select(Invoice)
        .options(
            selectinload(Invoice.supplier),
            selectinload(Invoice.lines).selectinload(InvoiceLine.product),
        )
        .where(Invoice.id == invoice_id)
    )  # type: ignore[return-value]
