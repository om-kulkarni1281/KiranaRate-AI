"""Minimal Product SKU & Supplier lookup/quick-create routes supporting Invoice Review."""

from __future__ import annotations

import re
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_csrf, require_current_user
from app.models import Product, Supplier, User
from app.schemas.invoices import (
    ProductQuickCreate,
    ProductQuickOut,
    SupplierQuickCreate,
    SupplierQuickOut,
)
from app.services.sku_matcher import build_canonical_unit_key, normalize_supplier_name

router = APIRouter(tags=["catalog"])


def _generate_sku_code(name: str, pack_label: str) -> str:
    tokens = re.sub(r"[^A-Z0-9]+", "-", f"{name} {pack_label}".upper()).strip("-")
    prefix = "-".join([t for t in tokens.split("-") if t][:3])[:24] or "SKU"
    return f"{prefix}-{uuid.uuid4().hex[:4].upper()}"


@router.get("/products", response_model=List[ProductQuickOut])
def list_products(
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> List[ProductQuickOut]:
    stmt = select(Product).where(Product.is_active.is_(True)).order_by(Product.name.asc())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(q),
                Product.sku_code.ilike(q),
                Product.brand.ilike(q),
            )
        )
    return [ProductQuickOut.model_validate(p) for p in db.scalars(stmt).all()]


@router.post(
    "/products",
    response_model=ProductQuickOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_product(
    payload: ProductQuickCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> ProductQuickOut:
    sku_code = (payload.sku_code or "").strip().upper() or _generate_sku_code(
        payload.name, payload.pack_size_label
    )
    canonical_unit_key = build_canonical_unit_key(payload.pack_value, payload.pack_unit)

    product = Product(
        sku_code=sku_code,
        name=payload.name.strip(),
        brand=payload.brand.strip() if payload.brand else None,
        pack_size_label=payload.pack_size_label.strip(),
        pack_value=payload.pack_value,
        pack_unit=payload.pack_unit.strip().lower(),
        canonical_unit_key=canonical_unit_key,
        is_active=True,
    )
    try:
        db.add(product)
        db.commit()
        db.refresh(product)
        return ProductQuickOut.model_validate(product)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Product SKU '{sku_code}' already exists.",
        ) from exc


@router.get("/suppliers", response_model=List[SupplierQuickOut])
def list_suppliers(
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> List[SupplierQuickOut]:
    stmt = select(Supplier).where(Supplier.is_active.is_(True)).order_by(Supplier.name.asc())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(Supplier.name.ilike(q))
    return [SupplierQuickOut.model_validate(s) for s in db.scalars(stmt).all()]


@router.post(
    "/suppliers",
    response_model=SupplierQuickOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_supplier(
    payload: SupplierQuickCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> SupplierQuickOut:
    clean_name = payload.name.strip()
    norm = normalize_supplier_name(clean_name)
    existing = db.scalar(select(Supplier).where(Supplier.normalized_name == norm))
    if existing is not None:
        return SupplierQuickOut.model_validate(existing)

    supplier = Supplier(
        name=clean_name,
        normalized_name=norm,
        phone=payload.phone.strip() if payload.phone else None,
        gstin=payload.gstin.strip().upper() if payload.gstin else None,
        is_active=True,
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return SupplierQuickOut.model_validate(supplier)
