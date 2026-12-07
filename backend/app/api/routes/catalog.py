"""Products & Suppliers management routes (CRUD, stats, duplicate prevention, raw SKU mapping)."""

from __future__ import annotations

import re
import uuid
from datetime import date
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require_csrf, require_current_user, require_owner_or_admin
from app.services.khata_intel import build_khata_aging, dispatch_khata_reminders
from app.models import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Product,
    Purchase,
    Supplier,
    User,
)
from app.schemas.invoices import SupplierQuickCreate
from app.schemas.procurement import (
    MapRawLinesRequest,
    ProductCreateRequest,
    ProductManageOut,
    ProductUpdateRequest,
    PurchaseLedgerItemOut,
    SupplierDetailOut,
    SupplierInvoiceBrief,
    SupplierManageOut,
    SupplierUpdateRequest,
    UnmappedRawLineOut,
)
from app.api.routes.ledger import purchase_to_ledger_item
from app.services.sku_matcher import normalize_supplier_name
from app.services.unit_normalization import (
    IncompatibleUnitError,
    build_canonical_unit_key,
    normalize_product_name,
    normalize_unit_token,
)

router = APIRouter(tags=["catalog"])


def _generate_sku_code(name: str, pack_label: str) -> str:
    tokens = re.sub(r"[^A-Z0-9]+", "-", f"{name} {pack_label}".upper()).strip("-")
    prefix = "-".join([t for t in tokens.split("-") if t][:3])[:24] or "SKU"
    return f"{prefix}-{uuid.uuid4().hex[:4].upper()}"


def _build_product_out(db: Session, products: List[Product]) -> List[ProductManageOut]:
    if not products:
        return []
    product_ids = [p.id for p in products]

    # Purchase counts & latest rate per product
    purchase_rows = list(
        db.scalars(
            select(Purchase)
            .where(Purchase.product_id.in_(product_ids))
            .order_by(Purchase.purchase_date.desc(), Purchase.id.desc())
        ).all()
    )
    counts: Dict[int, int] = {}
    latest_rates: Dict[int, int] = {}
    for row in purchase_rows:
        counts[row.product_id] = counts.get(row.product_id, 0) + 1
        if row.product_id not in latest_rates:
            latest_rates[row.product_id] = row.normalized_unit_price_paise

    # Distinct raw descriptions mapped to each product
    raw_lines = db.execute(
        select(InvoiceLine.product_id, InvoiceLine.raw_product_name)
        .where(InvoiceLine.product_id.in_(product_ids))
        .distinct()
    ).all()
    raw_map: Dict[int, List[str]] = {}
    for pid, raw_name in raw_lines:
        if pid is not None and raw_name:
            raw_map.setdefault(pid, [])
            if raw_name not in raw_map[pid]:
                raw_map[pid].append(raw_name)

    return [
        ProductManageOut(
            id=p.id,
            sku_code=p.sku_code,
            name=p.name,
            brand=p.brand,
            category=p.category,
            pack_size_label=p.pack_size_label,
            pack_value=p.pack_value,
            pack_unit=p.pack_unit,
            canonical_unit_key=p.canonical_unit_key,
            is_active=p.is_active,
            purchase_count=counts.get(p.id, 0),
            latest_unit_price_paise=latest_rates.get(p.id),
            mapped_raw_descriptions=raw_map.get(p.id, [])[:8],
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
        for p in products
    ]


# ---------------------------------------------------------------------------
# Products Endpoints
# ---------------------------------------------------------------------------

@router.get("/products", response_model=List[ProductManageOut])
def list_products(
    search: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None, max_length=80),
    active_only: bool = Query(default=True),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> List[ProductManageOut]:
    stmt = select(Product).order_by(Product.name.asc())
    if _user.store_id is not None:
        stmt = stmt.where(Product.store_id == _user.store_id)
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True))
    if category and category.strip() and category.upper() != "ALL":
        stmt = stmt.where(func.lower(Product.category) == category.strip().lower())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(q),
                Product.sku_code.ilike(q),
                Product.brand.ilike(q),
                Product.category.ilike(q),
            )
        )
    products = list(db.scalars(stmt).all())
    return _build_product_out(db, products)


@router.get("/products/unmapped-lines", response_model=List[UnmappedRawLineOut])
def list_unmapped_raw_lines(
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> List[UnmappedRawLineOut]:
    """List raw extracted invoice descriptions awaiting product SKU mapping."""
    unmapped_stmt = (
        select(InvoiceLine)
        .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
        .options(selectinload(InvoiceLine.invoice))
        .where(
            InvoiceLine.product_id.is_(None),
            Invoice.status.in_([InvoiceStatus.PENDING_REVIEW, InvoiceStatus.QUEUED]),
        )
    )
    if _user.store_id is not None:
        unmapped_stmt = unmapped_stmt.where(Invoice.store_id == _user.store_id)
    rows = list(db.scalars(unmapped_stmt.order_by(InvoiceLine.id.desc()).limit(100)).all())
    return [
        UnmappedRawLineOut(
            line_id=ln.id,
            invoice_id=ln.invoice_id,
            invoice_uid=ln.invoice.invoice_uid,
            invoice_number=ln.invoice.invoice_number,
            raw_product_name=ln.raw_product_name,
            raw_pack_size=ln.raw_pack_size,
            raw_quantity=ln.raw_quantity,
            raw_unit=ln.raw_unit,
        )
        for ln in rows
    ]


@router.post(
    "/products",
    response_model=ProductManageOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_product(
    payload: ProductCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> ProductManageOut:
    clean_name = payload.name.strip()
    norm_name = normalize_product_name(clean_name)
    try:
        canonical_unit_key = build_canonical_unit_key(payload.pack_value, payload.pack_unit)
        norm_pack_unit = normalize_unit_token(payload.pack_unit)
    except IncompatibleUnitError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    # Prevent accidental duplicate product within this store (same normalized name + canonical pack basis)
    dup_filters = [
        Product.normalized_name == norm_name,
        Product.canonical_unit_key == canonical_unit_key,
    ]
    if _user.store_id is not None:
        dup_filters.append(Product.store_id == _user.store_id)
    dup_name = db.scalar(select(Product).where(*dup_filters))
    if dup_name is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Product '{dup_name.name}' ({dup_name.pack_size_label}) already exists as SKU {dup_name.sku_code}.",
        )

    sku_code = (payload.sku_code or "").strip().upper() or _generate_sku_code(
        clean_name, payload.pack_size_label
    )

    product = Product(
        store_id=_user.store_id,
        sku_code=sku_code,
        name=clean_name,
        normalized_name=norm_name,
        brand=payload.brand.strip() if payload.brand else None,
        category=payload.category.strip() if payload.category else None,
        pack_size_label=payload.pack_size_label.strip(),
        pack_value=payload.pack_value,
        pack_unit=norm_pack_unit,
        canonical_unit_key=canonical_unit_key,
        is_active=True,
    )
    try:
        db.add(product)
        db.commit()
        db.refresh(product)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Product SKU '{sku_code}' or identical product/pack already exists.",
        ) from exc

    return _build_product_out(db, [product])[0]


@router.patch(
    "/products/{product_id}",
    response_model=ProductManageOut,
    dependencies=[Depends(require_csrf)],
)
def update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> ProductManageOut:
    p_stmt = select(Product).where(Product.id == product_id)
    if _user.store_id is not None:
        p_stmt = p_stmt.where(Product.store_id == _user.store_id)
    product = db.scalar(p_stmt)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    new_name = payload.name.strip() if payload.name is not None else product.name
    new_norm_name = normalize_product_name(new_name)
    new_pack_value = payload.pack_value if payload.pack_value is not None else product.pack_value
    new_pack_unit_raw = payload.pack_unit if payload.pack_unit is not None else product.pack_unit

    try:
        new_canonical_key = build_canonical_unit_key(new_pack_value, new_pack_unit_raw)
        new_pack_unit = normalize_unit_token(new_pack_unit_raw)
    except IncompatibleUnitError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    if new_canonical_key != product.canonical_unit_key:
        has_purchases = db.scalar(
            select(func.count()).select_from(Purchase).where(Purchase.product_id == product.id)
        )
        if has_purchases and has_purchases > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot change canonical pack unit after verified purchases exist; create a new SKU instead.",
            )

    dup_filters = [
        Product.id != product.id,
        Product.normalized_name == new_norm_name,
        Product.canonical_unit_key == new_canonical_key,
    ]
    if _user.store_id is not None:
        dup_filters.append(Product.store_id == _user.store_id)
    dup = db.scalar(select(Product).where(*dup_filters))
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Another product '{dup.name}' already uses this name and pack basis.",
        )

    if payload.sku_code is not None:
        product.sku_code = payload.sku_code.strip().upper()
    product.name = new_name
    product.normalized_name = new_norm_name
    if payload.brand is not None:
        product.brand = payload.brand.strip() or None
    if payload.category is not None:
        product.category = payload.category.strip() or None
    if payload.pack_size_label is not None:
        product.pack_size_label = payload.pack_size_label.strip()
    product.pack_value = new_pack_value
    product.pack_unit = new_pack_unit
    product.canonical_unit_key = new_canonical_key
    if payload.is_active is not None:
        product.is_active = payload.is_active

    try:
        db.commit()
        db.refresh(product)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate SKU code or product name conflict.",
        ) from exc

    return _build_product_out(db, [product])[0]


@router.post(
    "/products/{product_id}/map-lines",
    dependencies=[Depends(require_csrf)],
)
def map_raw_lines_to_product(
    product_id: int,
    payload: MapRawLinesRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> dict[str, int]:
    mp_stmt = select(Product).where(Product.id == product_id, Product.is_active.is_(True))
    if _user.store_id is not None:
        mp_stmt = mp_stmt.where(Product.store_id == _user.store_id)
    product = db.scalar(mp_stmt)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active product not found.")

    ml_stmt = (
        select(InvoiceLine)
        .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
        .where(
            InvoiceLine.id.in_(payload.line_ids),
            Invoice.status.in_([InvoiceStatus.PENDING_REVIEW, InvoiceStatus.QUEUED]),
        )
    )
    if _user.store_id is not None:
        ml_stmt = ml_stmt.where(Invoice.store_id == _user.store_id)
    lines = list(db.scalars(ml_stmt).all())
    for ln in lines:
        ln.product_id = product.id
    db.commit()
    return {"mapped_count": len(lines)}


# ---------------------------------------------------------------------------
# Suppliers Endpoints
# ---------------------------------------------------------------------------

def _build_supplier_out(db: Session, suppliers: List[Supplier]) -> List[SupplierManageOut]:
    if not suppliers:
        return []
    sup_ids = [s.id for s in suppliers]

    inv_counts_rows = db.execute(
        select(
            Invoice.supplier_id,
            func.count(),
            func.coalesce(
                func.sum(
                    func.coalesce(Invoice.total_paise, 0) - func.coalesce(Invoice.paid_paise, 0)
                ),
                0,
            ),
        )
        .where(
            Invoice.supplier_id.in_(sup_ids),
            Invoice.status.in_([InvoiceStatus.APPROVED, InvoiceStatus.POSTED]),
        )
        .group_by(Invoice.supplier_id)
    ).all()
    inv_counts = {sid: int(cnt) for sid, cnt, _ in inv_counts_rows if sid is not None}
    inv_outstanding = {
        sid: max(0, int(out_amt)) for sid, _, out_amt in inv_counts_rows if sid is not None
    }

    purchase_agg_rows = db.execute(
        select(
            Purchase.supplier_id,
            func.count(),
            func.coalesce(func.sum(Purchase.net_amount_paise), 0),
            func.max(Purchase.purchase_date),
        )
        .where(Purchase.supplier_id.in_(sup_ids))
        .group_by(Purchase.supplier_id)
    ).all()
    pur_stats: Dict[int, tuple[int, int, Optional[date]]] = {
        sid: (int(cnt), int(spend), last_dt)
        for sid, cnt, spend, last_dt in purchase_agg_rows
    }

    out: List[SupplierManageOut] = []
    for s in suppliers:
        p_cnt, spend, last_dt = pur_stats.get(s.id, (0, 0, None))
        out.append(
            SupplierManageOut(
                id=s.id,
                name=s.name,
                normalized_name=s.normalized_name,
                phone=s.phone,
                gstin=s.gstin,
                credit_days=int(s.credit_days or 0),
                is_active=s.is_active,
                verified_invoices_count=inv_counts.get(s.id, 0),
                verified_purchases_count=p_cnt,
                total_spend_paise=spend,
                outstanding_paise=inv_outstanding.get(s.id, 0),
                last_purchase_date=last_dt,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
        )
    return out


@router.get("/suppliers", response_model=List[SupplierManageOut])
def list_suppliers(
    search: Optional[str] = Query(default=None, max_length=120),
    active_only: bool = Query(default=True),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> List[SupplierManageOut]:
    stmt = select(Supplier).order_by(Supplier.name.asc())
    if _user.store_id is not None:
        stmt = stmt.where(Supplier.store_id == _user.store_id)
    if active_only:
        stmt = stmt.where(Supplier.is_active.is_(True))
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Supplier.name.ilike(q),
                Supplier.gstin.ilike(q),
                Supplier.phone.ilike(q),
            )
        )
    suppliers = list(db.scalars(stmt).all())
    return _build_supplier_out(db, suppliers)


@router.get("/suppliers/khata-aging")
def get_khata_aging_summary(
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Return store-scoped 7/15/30-day payable aging and overdue/upcoming supplier dues."""
    return build_khata_aging(db, store_id=_user.store_id)


@router.post("/suppliers/khata-reminders/dispatch", dependencies=[Depends(require_csrf)])
def trigger_khata_reminders(
    request: Request,
    upcoming_days: int = Query(default=3, ge=0, le=30),
    db: Session = Depends(get_db),
    user: User = Depends(require_owner_or_admin),
) -> dict[str, object]:
    """Dispatch deduplicated Khata due-date reminders via connected notification channel."""
    return dispatch_khata_reminders(
        db,
        store_id=user.store_id,
        provider=request.app.state.notification_provider,
        upcoming_days=upcoming_days,
    )


@router.get("/suppliers/{supplier_id}", response_model=SupplierDetailOut)
def get_supplier_detail(
    supplier_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> SupplierDetailOut:
    sup_stmt = select(Supplier).where(Supplier.id == supplier_id)
    if _user.store_id is not None:
        sup_stmt = sup_stmt.where(Supplier.store_id == _user.store_id)
    supplier = db.scalar(sup_stmt)
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")

    summary = _build_supplier_out(db, [supplier])[0]

    invoices = list(
        db.scalars(
            select(Invoice)
            .where(
                Invoice.supplier_id == supplier.id,
                Invoice.status.in_([InvoiceStatus.APPROVED, InvoiceStatus.POSTED]),
            )
            .order_by(Invoice.invoice_date.desc(), Invoice.id.desc())
            .limit(20)
        ).all()
    )
    purchases = list(
        db.scalars(
            select(Purchase)
            .options(
                selectinload(Purchase.invoice),
                selectinload(Purchase.product),
                selectinload(Purchase.supplier),
            )
            .where(Purchase.supplier_id == supplier.id)
            .order_by(Purchase.purchase_date.desc(), Purchase.id.desc())
            .limit(30)
        ).all()
    )

    return SupplierDetailOut(
        **summary.model_dump(),
        recent_invoices=[
            SupplierInvoiceBrief(
                id=inv.id,
                invoice_uid=inv.invoice_uid,
                invoice_number=inv.invoice_number,
                invoice_date=inv.invoice_date,
                total_paise=inv.total_paise,
                status=inv.status.value,
            )
            for inv in invoices
        ],
        recent_purchases=[purchase_to_ledger_item(p) for p in purchases],
    )


@router.post(
    "/suppliers",
    response_model=SupplierManageOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_supplier(
    payload: SupplierQuickCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> SupplierManageOut:
    clean_name = payload.name.strip()
    norm = normalize_supplier_name(clean_name)
    ex_stmt = select(Supplier).where(Supplier.normalized_name == norm)
    if _user.store_id is not None:
        ex_stmt = ex_stmt.where(Supplier.store_id == _user.store_id)
    existing = db.scalar(ex_stmt)
    if existing is not None:
        return _build_supplier_out(db, [existing])[0]

    supplier = Supplier(
        store_id=_user.store_id,
        name=clean_name,
        normalized_name=norm,
        phone=payload.phone.strip() if payload.phone else None,
        gstin=payload.gstin.strip().upper() if payload.gstin else None,
        credit_days=int(payload.credit_days or 0),
        is_active=True,
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return _build_supplier_out(db, [supplier])[0]


@router.patch(
    "/suppliers/{supplier_id}",
    response_model=SupplierManageOut,
    dependencies=[Depends(require_csrf)],
)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> SupplierManageOut:
    sup_stmt = select(Supplier).where(Supplier.id == supplier_id)
    if _user.store_id is not None:
        sup_stmt = sup_stmt.where(Supplier.store_id == _user.store_id)
    supplier = db.scalar(sup_stmt)
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")

    if payload.name is not None:
        clean_name = payload.name.strip()
        norm = normalize_supplier_name(clean_name)
        dup_stmt = select(Supplier).where(Supplier.id != supplier.id, Supplier.normalized_name == norm)
        if _user.store_id is not None:
            dup_stmt = dup_stmt.where(Supplier.store_id == _user.store_id)
        dup = db.scalar(dup_stmt)
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Supplier '{dup.name}' already exists.",
            )
        supplier.name = clean_name
        supplier.normalized_name = norm

    if payload.phone is not None:
        supplier.phone = payload.phone.strip() or None
    if payload.gstin is not None:
        supplier.gstin = payload.gstin.strip().upper() or None
    if payload.credit_days is not None:
        supplier.credit_days = int(payload.credit_days)
    if payload.is_active is not None:
        supplier.is_active = payload.is_active

    db.commit()
    db.refresh(supplier)
    return _build_supplier_out(db, [supplier])[0]
