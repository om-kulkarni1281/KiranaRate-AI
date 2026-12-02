"""Verified Purchase Ledger API routes (search, filters, sorting, pagination, CSV export)."""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require_current_user
from app.models import Invoice, Product, Purchase, Supplier, User
from app.schemas.procurement import PurchaseLedgerItemOut, PurchaseLedgerListResponse
from app.services.unit_normalization import compute_standard_base_rate

router = APIRouter(prefix="/purchases", tags=["ledger"])


def _safe_csv_cell(val: object) -> str:
    """Neutralize spreadsheet formula triggers per OWASP CSV Injection guidance."""
    text = "" if val is None else str(val)
    stripped = text.lstrip()
    if (text and text[0] in ("=", "+", "-", "@", "\t", "\r")) or (
        stripped and stripped[0] in ("=", "+", "-", "@")
    ):
        return f"'{text}"
    return text


def _build_filtered_query(
    *,
    product_id: Optional[int],
    supplier_id: Optional[int],
    search: Optional[str],
    date_from: Optional[date],
    date_to: Optional[date],
    comparable_only: bool,
    sort_by: str,
    sort_dir: str,
):
    stmt = (
        select(Purchase)
        .join(Invoice, Purchase.invoice_id == Invoice.id)
        .join(Product, Purchase.product_id == Product.id)
        .join(Supplier, Purchase.supplier_id == Supplier.id)
        .options(
            selectinload(Purchase.invoice),
            selectinload(Purchase.product),
            selectinload(Purchase.supplier),
        )
    )

    if product_id is not None:
        stmt = stmt.where(Purchase.product_id == product_id)
    if supplier_id is not None:
        stmt = stmt.where(Purchase.supplier_id == supplier_id)
    if date_from is not None:
        stmt = stmt.where(Purchase.purchase_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Purchase.purchase_date <= date_to)
    if comparable_only:
        stmt = stmt.where(Purchase.is_comparable.is_(True))
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(q),
                Product.sku_code.ilike(q),
                Supplier.name.ilike(q),
                Invoice.invoice_number.ilike(q),
                Invoice.invoice_uid.ilike(q),
            )
        )

    sort_col_map = {
        "purchase_date": Purchase.purchase_date,
        "net_amount_paise": Purchase.net_amount_paise,
        "normalized_unit_price_paise": Purchase.normalized_unit_price_paise,
    }
    col = sort_col_map.get(sort_by, Purchase.purchase_date)
    if sort_dir.lower() == "asc":
        stmt = stmt.order_by(col.asc(), Purchase.id.asc())
    else:
        stmt = stmt.order_by(col.desc(), Purchase.id.desc())

    return stmt


def purchase_to_ledger_item(p: Purchase) -> PurchaseLedgerItemOut:
    std_rate, std_label = compute_standard_base_rate(
        p.canonical_unit_key,
        p.normalized_unit_price_paise,
    )
    return PurchaseLedgerItemOut(
        id=p.id,
        invoice_id=p.invoice_id,
        invoice_uid=p.invoice.invoice_uid,
        invoice_number=p.invoice.invoice_number,
        product_id=p.product_id,
        product_sku=p.product.sku_code,
        product_name=p.product.name,
        pack_size_label=p.product.pack_size_label,
        supplier_id=p.supplier_id,
        supplier_name=p.supplier.name,
        purchase_date=p.purchase_date,
        quantity=p.quantity,
        unit=p.unit,
        normalized_quantity=p.normalized_quantity,
        net_amount_paise=p.net_amount_paise,
        normalized_unit_price_paise=p.normalized_unit_price_paise,
        canonical_unit_key=p.canonical_unit_key,
        standard_base_rate_paise=std_rate,
        standard_base_unit_label=std_label,
        is_comparable=p.is_comparable,
        exclusion_reason=p.exclusion_reason,
        created_at=p.created_at,
    )


@router.get("", response_model=PurchaseLedgerListResponse)
def list_purchases(
    product_id: Optional[int] = Query(default=None),
    supplier_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    comparable_only: bool = Query(default=False),
    sort_by: str = Query(default="purchase_date"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> PurchaseLedgerListResponse:
    base_stmt = _build_filtered_query(
        product_id=product_id,
        supplier_id=supplier_id,
        search=search,
        date_from=date_from,
        date_to=date_to,
        comparable_only=comparable_only,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    if _user.store_id is not None:
        base_stmt = base_stmt.where(Purchase.store_id == _user.store_id)

    subq = base_stmt.order_by(None).with_only_columns(
        func.count(Purchase.id),
        func.coalesce(func.sum(Purchase.net_amount_paise), 0),
    )
    total_count, total_amount_paise = db.execute(subq).one()
    paged = list(db.scalars(base_stmt.limit(limit).offset(offset)).all())

    return PurchaseLedgerListResponse(
        items=[purchase_to_ledger_item(p) for p in paged],
        total=int(total_count or 0),
        total_net_amount_paise=int(total_amount_paise or 0),
    )


@router.get("/export/csv")
def export_purchases_csv(
    product_id: Optional[int] = Query(default=None),
    supplier_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    comparable_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> Response:
    stmt = _build_filtered_query(
        product_id=product_id,
        supplier_id=supplier_id,
        search=search,
        date_from=date_from,
        date_to=date_to,
        comparable_only=comparable_only,
        sort_by="purchase_date",
        sort_dir="desc",
    )
    if _user.store_id is not None:
        stmt = stmt.where(Purchase.store_id == _user.store_id)
    rows = list(db.scalars(stmt).all())

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Purchase ID",
        "Purchase Date",
        "Invoice UID",
        "Invoice Number",
        "Supplier Name",
        "SKU Code",
        "Product Name",
        "Pack Size",
        "Billed Quantity",
        "Billed Unit",
        "Normalized Quantity",
        "Canonical Unit Key",
        "Net Amount (INR)",
        "Normalized Unit Price (INR)",
        "Comparable",
    ])
    for p in rows:
        writer.writerow([
            p.id,
            p.purchase_date.isoformat(),
            _safe_csv_cell(p.invoice.invoice_uid),
            _safe_csv_cell(p.invoice.invoice_number or ""),
            _safe_csv_cell(p.supplier.name),
            _safe_csv_cell(p.product.sku_code),
            _safe_csv_cell(p.product.name),
            _safe_csv_cell(p.product.pack_size_label),
            str(p.quantity),
            _safe_csv_cell(p.unit),
            str(p.normalized_quantity),
            _safe_csv_cell(p.canonical_unit_key),
            f"{p.net_amount_paise / 100:.2f}",
            f"{p.normalized_unit_price_paise / 100:.2f}",
            "YES" if p.is_comparable else "EXCLUDED",
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="kiranaiq_purchase_ledger.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )
