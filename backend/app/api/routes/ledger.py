"""Verified Purchase Ledger API routes (search, filters, sorting, pagination, CSV export)."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date
from typing import Optional
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require_current_user
from app.models import Invoice, InvoiceStatus, Product, Purchase, Supplier, User
from app.schemas.procurement import PurchaseLedgerItemOut, PurchaseLedgerListResponse
from app.services.unit_normalization import compute_standard_base_rate

router = APIRouter(prefix="/purchases", tags=["ledger"])

_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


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


@router.get("/export/gst.csv")
def export_gst_register_csv(
    supplier_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> Response:
    """Export GSTR-2/2B-ready purchase GST register CSV with GSTIN validation and CGST/SGST/IGST split."""
    stmt = (
        select(Invoice)
        .options(selectinload(Invoice.supplier))
        .where(Invoice.status.in_([InvoiceStatus.POSTED, InvoiceStatus.APPROVED]))
        .order_by(Invoice.invoice_date.desc(), Invoice.id.desc())
    )
    if _user.store_id is not None:
        stmt = stmt.where(Invoice.store_id == _user.store_id)
    if supplier_id is not None:
        stmt = stmt.where(Invoice.supplier_id == supplier_id)
    if date_from is not None:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.join(Supplier, Invoice.supplier_id == Supplier.id, isouter=True).where(
            or_(
                Invoice.invoice_uid.ilike(term),
                Invoice.invoice_number.ilike(term),
                Supplier.name.ilike(term),
                Supplier.gstin.ilike(term),
            )
        )

    invoices = list(db.scalars(stmt).all())
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Invoice UID",
        "Invoice Date",
        "Invoice Number",
        "Supplier Name",
        "Supplier GSTIN",
        "GSTIN Valid",
        "Taxable Value (INR)",
        "CGST (INR)",
        "SGST (INR)",
        "IGST (INR)",
        "Total Tax (INR)",
        "Invoice Total (INR)",
        "Payment Status",
    ])

    for inv in invoices:
        gstin = ((inv.supplier.gstin if inv.supplier else None) or "").strip().upper()
        gstin_valid = "YES" if gstin and _GSTIN_RE.match(gstin) else ("MISSING" if not gstin else "INVALID")
        total_p = int(inv.total_paise or 0)
        tax_p = int(inv.tax_paise or 0)
        taxable_p = int(inv.subtotal_paise) if inv.subtotal_paise is not None else max(0, total_p - tax_p)

        cgst_p = 0
        sgst_p = 0
        igst_p = 0
        if inv.tax_breakdown_json:
            try:
                tb = json.loads(inv.tax_breakdown_json)
                if isinstance(tb, dict):
                    cgst_p = int(tb.get("cgst_paise") or 0)
                    sgst_p = int(tb.get("sgst_paise") or 0)
                    igst_p = int(tb.get("igst_paise") or 0)
            except (ValueError, TypeError):
                pass
        if tax_p > 0 and (cgst_p + sgst_p + igst_p) == 0:
            cgst_p = tax_p // 2
            sgst_p = tax_p - cgst_p

        writer.writerow([
            _safe_csv_cell(inv.invoice_uid),
            inv.invoice_date.isoformat() if inv.invoice_date else "",
            _safe_csv_cell(inv.invoice_number or ""),
            _safe_csv_cell(inv.supplier.name if inv.supplier else (inv.extracted_supplier_name or "")),
            _safe_csv_cell(gstin),
            gstin_valid,
            f"{taxable_p / 100:.2f}",
            f"{cgst_p / 100:.2f}",
            f"{sgst_p / 100:.2f}",
            f"{igst_p / 100:.2f}",
            f"{tax_p / 100:.2f}",
            f"{total_p / 100:.2f}",
            _safe_csv_cell(inv.payment_status or "UNPAID"),
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="kiranaiq_gst_register.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/export/tally.xml")
def export_tally_vouchers_xml(
    supplier_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> Response:
    """Export posted purchase invoices as TallyPrime / Tally.ERP9 XML Purchase Vouchers."""
    stmt = (
        select(Invoice)
        .options(selectinload(Invoice.supplier))
        .where(Invoice.status.in_([InvoiceStatus.POSTED, InvoiceStatus.APPROVED]))
        .order_by(Invoice.invoice_date.desc(), Invoice.id.desc())
    )
    if _user.store_id is not None:
        stmt = stmt.where(Invoice.store_id == _user.store_id)
    if supplier_id is not None:
        stmt = stmt.where(Invoice.supplier_id == supplier_id)
    if date_from is not None:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.join(Supplier, Invoice.supplier_id == Supplier.id, isouter=True).where(
            or_(
                Invoice.invoice_uid.ilike(term),
                Invoice.invoice_number.ilike(term),
                Supplier.name.ilike(term),
            )
        )

    invoices = list(db.scalars(stmt).all())
    voucher_blocks: list[str] = []
    for inv in invoices:
        dt_str = inv.invoice_date.strftime("%Y%m%d") if inv.invoice_date else "20260101"
        party_name = xml_escape(
            (inv.supplier.name if inv.supplier else (inv.extracted_supplier_name or "Cash Supplier")).strip()
        )
        vch_no = xml_escape((inv.invoice_number or inv.invoice_uid).strip())
        total_p = int(inv.total_paise or 0)
        tax_p = int(inv.tax_paise or 0)
        taxable_p = int(inv.subtotal_paise) if inv.subtotal_paise is not None else max(0, total_p - tax_p)

        tax_entries = ""
        if tax_p > 0:
            tax_entries = (
                f"          <ALLLEDGERENTRIES.LIST>\n"
                f"            <LEDGERNAME>Input GST</LEDGERNAME>\n"
                f"            <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>\n"
                f"            <AMOUNT>-{tax_p / 100:.2f}</AMOUNT>\n"
                f"          </ALLLEDGERENTRIES.LIST>\n"
            )

        voucher_blocks.append(
            "      <TALLYMESSAGE xmlns:UDF=\"TallyUDF\">\n"
            "        <VOUCHER VCHTYPE=\"Purchase\" ACTION=\"Create\">\n"
            f"          <DATE>{dt_str}</DATE>\n"
            f"          <EFFECTIVEDATE>{dt_str}</EFFECTIVEDATE>\n"
            f"          <VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME>\n"
            f"          <VOUCHERNUMBER>{vch_no}</VOUCHERNUMBER>\n"
            f"          <PARTYLEDGERNAME>{party_name}</PARTYLEDGERNAME>\n"
            "          <ALLLEDGERENTRIES.LIST>\n"
            f"            <LEDGERNAME>{party_name}</LEDGERNAME>\n"
            "            <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>\n"
            f"            <AMOUNT>{total_p / 100:.2f}</AMOUNT>\n"
            "          </ALLLEDGERENTRIES.LIST>\n"
            "          <ALLLEDGERENTRIES.LIST>\n"
            "            <LEDGERNAME>Purchase Account</LEDGERNAME>\n"
            "            <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>\n"
            f"            <AMOUNT>-{taxable_p / 100:.2f}</AMOUNT>\n"
            "          </ALLLEDGERENTRIES.LIST>\n"
            f"{tax_entries}"
            "        </VOUCHER>\n"
            "      </TALLYMESSAGE>"
        )

    xml_body = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<ENVELOPE>\n"
        "  <HEADER>\n"
        "    <TALLYREQUEST>Import Data</TALLYREQUEST>\n"
        "  </HEADER>\n"
        "  <BODY>\n"
        "    <IMPORTDATA>\n"
        "      <REQUESTDESC>\n"
        "        <REPORTNAME>Vouchers</REPORTNAME>\n"
        "      </REQUESTDESC>\n"
        "      <REQUESTDATA>\n"
        + "\n".join(voucher_blocks)
        + "\n      </REQUESTDATA>\n"
        "    </IMPORTDATA>\n"
        "  </BODY>\n"
        "</ENVELOPE>\n"
    )
    return Response(
        content=xml_body,
        media_type="application/xml; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="kiranaiq_tally_vouchers.xml"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/itc-summary")
def get_monthly_itc_summary(
    month_ym: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Return monthly GST Input Tax Credit (ITC) breakdown for posted invoices."""
    target_ym = month_ym or date.today().strftime("%Y-%m")
    yr, mo = map(int, target_ym.split("-"))
    start_dt = date(yr, mo, 1)
    end_dt = date(yr + 1, 1, 1) if mo == 12 else date(yr, mo + 1, 1)

    stmt = select(Invoice).where(
        Invoice.status.in_([InvoiceStatus.APPROVED, InvoiceStatus.POSTED]),
        Invoice.invoice_date >= start_dt,
        Invoice.invoice_date < end_dt,
    )
    if current_user.store_id is not None:
        stmt = stmt.where(Invoice.store_id == current_user.store_id)

    invoices = list(db.scalars(stmt).all())
    cgst_p = 0
    sgst_p = 0
    igst_p = 0
    cess_p = 0
    total_tax_p = 0
    taxable_p = 0
    total_inv_p = 0

    for inv in invoices:
        t_p = int(inv.total_paise or 0)
        tx_p = int(inv.tax_paise or 0)
        sub_p = int(inv.subtotal_paise) if inv.subtotal_paise is not None else max(0, t_p - tx_p)
        total_inv_p += t_p
        total_tax_p += tx_p
        taxable_p += sub_p
        if inv.tax_breakdown_json:
            try:
                tb = json.loads(inv.tax_breakdown_json)
                if isinstance(tb, dict):
                    cgst_p += int(round(float(tb.get("cgst") or 0) * 100))
                    sgst_p += int(round(float(tb.get("sgst") or 0) * 100))
                    igst_p += int(round(float(tb.get("igst") or 0) * 100))
                    cess_p += int(round(float(tb.get("cess") or 0) * 100))
            except Exception:
                pass

    return {
        "month_ym": target_ym,
        "invoice_count": len(invoices),
        "taxable_paise": taxable_p,
        "cgst_paise": cgst_p,
        "sgst_paise": sgst_p,
        "igst_paise": igst_p,
        "cess_paise": cess_p,
        "total_tax_paise": total_tax_p,
        "total_invoice_paise": total_inv_p,
    }
