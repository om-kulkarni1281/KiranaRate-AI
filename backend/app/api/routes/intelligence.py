"""Price Intelligence and Dashboard Overview API routes."""

from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, require_current_user
from app.api.routes.ledger import _safe_csv_cell
from app.core.config import Settings
from app.models import Supplier, User
from app.schemas.procurement import (
    DashboardOverviewResponse,
    ProductPriceComparisonListResponse,
    ProductPriceIntelligenceDetail,
)
from app.services.digest_service import (
    build_smart_reorder_recommendations,
    build_weekly_business_digest,
)
from app.services.procurement_intel import (
    build_business_forecast,
    build_dashboard_overview,
    build_price_comparison_list,
    build_product_intelligence_detail,
)
from app.services.subscription_service import get_store_usage_summary

router = APIRouter(tags=["intelligence"])


@router.get("/intelligence/products", response_model=ProductPriceComparisonListResponse)
def list_product_price_comparisons(
    lookback_days: Optional[int] = Query(default=None, ge=1, le=730),
    min_gap_pct: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> ProductPriceComparisonListResponse:
    days = lookback_days if lookback_days is not None else cfg.price_alert_lookback_days
    gap_pct = min_gap_pct if min_gap_pct is not None else cfg.price_alert_min_gap_pct
    return build_price_comparison_list(
        db,
        lookback_days=days,
        min_gap_pct=gap_pct,
        min_gap_paise=cfg.price_alert_min_gap_paise,
        search=search,
        store_id=_user.store_id,
    )


@router.get("/intelligence/products/{product_id}", response_model=ProductPriceIntelligenceDetail)
def get_product_price_intelligence(
    product_id: int,
    lookback_days: Optional[int] = Query(default=None, ge=1, le=730),
    min_gap_pct: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> ProductPriceIntelligenceDetail:
    days = lookback_days if lookback_days is not None else cfg.price_alert_lookback_days
    gap_pct = min_gap_pct if min_gap_pct is not None else cfg.price_alert_min_gap_pct
    return build_product_intelligence_detail(
        db,
        product_id=product_id,
        lookback_days=days,
        min_gap_pct=gap_pct,
        min_gap_paise=cfg.price_alert_min_gap_paise,
        store_id=_user.store_id,
    )


@router.get("/dashboard/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    lookback_days: int = Query(default=30, ge=1, le=730),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> DashboardOverviewResponse:
    return build_dashboard_overview(
        db,
        lookback_days=lookback_days,
        min_gap_pct=cfg.price_alert_min_gap_pct,
        min_gap_paise=cfg.price_alert_min_gap_paise,
        store_id=_user.store_id,
    )


@router.get("/dashboard/usage")
def get_dashboard_usage(
    db: Session = Depends(get_db),
    user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Return current shop subscription plan, usage meters, and 80% quota warnings."""
    if user.store_id is None:
        return {
            "store_id": None,
            "plan_code": "PLATFORM",
            "plan_name": "Platform",
            "status": "ACTIVE",
            "invoices_used": 0,
            "monthly_invoice_limit": None,
            "staff_used": 0,
            "max_staff_users": None,
            "storage_used_mb": 0.0,
            "storage_limit_mb": None,
            "warning_80_pct": False,
            "warnings": [],
        }
    return get_store_usage_summary(db, user.store_id)


@router.get("/intelligence/weekly-digest")
def get_weekly_digest(
    db: Session = Depends(get_db),
    user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Return store-scoped weekly spend, price increases, Khata dues, and review-only reorders."""
    return build_weekly_business_digest(db, store_id=user.store_id)


@router.get("/intelligence/reorder-recommendations")
def get_reorder_recommendations(
    lookback_days: int = Query(default=90, ge=14, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Return review-only reorder suggestions with reasoning, suggested quantities, and confidence."""
    return build_smart_reorder_recommendations(
        db,
        store_id=user.store_id,
        lookback_days=lookback_days,
    )


@router.get("/intelligence/reorder-sheet.csv")
def export_reorder_sheet_csv(
    lookback_days: Optional[int] = Query(default=None, ge=1, le=730),
    min_gap_pct: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> Response:
    """Export cheapest verified supplier per SKU as a reorder shopping list CSV."""
    days = lookback_days if lookback_days is not None else cfg.price_alert_lookback_days
    gap_pct = min_gap_pct if min_gap_pct is not None else cfg.price_alert_min_gap_pct
    data = build_price_comparison_list(
        db,
        lookback_days=days,
        min_gap_pct=gap_pct,
        min_gap_paise=cfg.price_alert_min_gap_paise,
        search=search,
        store_id=_user.store_id,
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "SKU Code",
            "Product Name",
            "Pack Size",
            "Best Historical Supplier",
            "Best Pack Rate (INR)",
            "Highest Pack Rate (INR)",
            "Savings Gap %",
            "Suppliers Compared",
        ]
    )
    for item in data.items:
        writer.writerow(
            [
                _safe_csv_cell(item.sku_code),
                _safe_csv_cell(item.product_name),
                _safe_csv_cell(item.pack_size_label),
                _safe_csv_cell(item.best_supplier_name),
                _safe_csv_cell(f"{item.best_historical_rate_paise / 100:.2f}"),
                _safe_csv_cell(f"{item.highest_historical_rate_paise / 100:.2f}"),
                _safe_csv_cell(str(item.pct_diff)),
                _safe_csv_cell(item.supplier_count),
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kiranaiq_reorder_sheet.csv"'},
    )


@router.get("/intelligence/purchase-orders")
def list_supplier_purchase_orders(
    lookback_days: Optional[int] = Query(default=None, ge=1, le=730),
    min_gap_pct: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> dict:
    """Group best-supplier reorder candidates into ready-to-send Purchase Order drafts."""
    days = lookback_days if lookback_days is not None else cfg.price_alert_lookback_days
    gap_pct = min_gap_pct if min_gap_pct is not None else cfg.price_alert_min_gap_pct
    data = build_price_comparison_list(
        db,
        lookback_days=days,
        min_gap_pct=gap_pct,
        min_gap_paise=cfg.price_alert_min_gap_paise,
        search=search,
        store_id=_user.store_id,
    )

    sup_rows = db.scalars(
        select(Supplier).where(Supplier.store_id == _user.store_id)
    ).all()
    sup_by_name = {s.name: s for s in sup_rows}

    grouped: dict[str, list] = {}
    for item in data.items:
        grouped.setdefault(item.best_supplier_name, []).append(item)

    orders = []
    for sup_name, items in sorted(grouped.items(), key=lambda kv: kv[0]):
        sup_obj = sup_by_name.get(sup_name)
        po_items = []
        est_total = 0
        lines_txt = []
        for idx, item in enumerate(items, start=1):
            rate = int(item.best_historical_rate_paise)
            est_total += rate
            po_items.append(
                {
                    "product_id": item.product_id,
                    "sku_code": item.sku_code,
                    "product_name": item.product_name,
                    "pack_size_label": item.pack_size_label,
                    "suggested_qty": 1,
                    "unit_rate_paise": rate,
                    "line_total_paise": rate,
                }
            )
            lines_txt.append(
                f"{idx}. {item.product_name} ({item.pack_size_label}) x 1 — ₹{rate / 100:.2f}"
            )

        whatsapp_text = (
            f"*Purchase Order — {sup_name}*\n"
            + "\n".join(lines_txt)
            + f"\n\nEstimated Total: ₹{est_total / 100:.2f}"
        )
        orders.append(
            {
                "supplier_id": sup_obj.id if sup_obj else None,
                "supplier_name": sup_name,
                "supplier_phone": sup_obj.phone if sup_obj else None,
                "supplier_gstin": sup_obj.gstin if sup_obj else None,
                "credit_days": sup_obj.credit_days if sup_obj else 0,
                "items": po_items,
                "estimated_total_paise": est_total,
                "whatsapp_text": whatsapp_text,
            }
        )

    return {"lookback_days": days, "total_orders": len(orders), "orders": orders}


@router.get("/intelligence/forecast")
def get_business_forecast(
    lookback_days: int = Query(default=30, ge=7, le=365),
    horizon_days: int = Query(default=30, ge=7, le=90),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Return spend run-rate, top categories, and restock cadence from verified history."""
    return build_business_forecast(
        db, lookback_days=lookback_days, horizon_days=horizon_days, store_id=_user.store_id
    )
