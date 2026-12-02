"""Cross-supplier price intelligence and verified procurement overview aggregations."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Invoice, InvoiceStatus, Product, Purchase, Supplier
from app.schemas.procurement import (
    DashboardOverviewResponse,
    ExcludedPurchaseInfo,
    MeaningfulPriceDiffOut,
    PriceTrendPoint,
    ProductPriceComparisonListResponse,
    ProductPriceComparisonSummary,
    ProductPriceIntelligenceDetail,
    SpendTrendPoint,
    SupplierInsightOut,
    SupplierRateSummary,
)
from app.services.unit_normalization import compute_standard_base_rate

_IST = ZoneInfo("Asia/Kolkata")
HISTORICAL_DISCLAIMER = (
    "All comparisons reflect verified historical purchase invoices only — "
    "not guaranteed current supplier quotations. Confirm live rates before ordering."
)


def _ist_today() -> date:
    return datetime.now(_IST).date()


def _summarize_product_group(
    *,
    product: Product,
    canonical_unit_key: str,
    rows: List[Purchase],
    min_gap_pct: float,
    min_gap_paise: int,
) -> Optional[Tuple[ProductPriceComparisonSummary, List[SupplierRateSummary], List[PriceTrendPoint], List[ExcludedPurchaseInfo]]]:
    comparable = [r for r in rows if r.is_comparable]
    excluded = [r for r in rows if not r.is_comparable]

    excluded_infos = [
        ExcludedPurchaseInfo(
            purchase_id=r.id,
            invoice_uid=r.invoice.invoice_uid,
            supplier_name=r.supplier.name,
            purchase_date=r.purchase_date,
            raw_quantity=r.quantity,
            raw_unit=r.unit,
            reason=r.exclusion_reason or "Excluded due to ambiguous or unconvertible unit.",
        )
        for r in sorted(excluded, key=lambda x: (x.purchase_date, x.id), reverse=True)
    ]

    if not comparable:
        return None

    # Sort chronologically for trend and latest detection
    chrono = sorted(comparable, key=lambda r: (r.purchase_date, r.id))
    latest_row = chrono[-1]
    best_row = min(comparable, key=lambda r: (r.normalized_unit_price_paise, r.purchase_date, r.id))
    highest_row = max(comparable, key=lambda r: (r.normalized_unit_price_paise, r.purchase_date, r.id))

    total_net_paise = sum(r.net_amount_paise for r in comparable)
    total_norm_qty = sum((Decimal(r.normalized_quantity) for r in comparable), Decimal("0"))
    if total_norm_qty > 0:
        avg_rate_paise = int(
            (Decimal(total_net_paise) / total_norm_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
    else:
        avg_rate_paise = int(
            (Decimal(sum(r.normalized_unit_price_paise for r in comparable)) / Decimal(len(comparable))).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )

    by_supplier: Dict[int, List[Purchase]] = defaultdict(list)
    for r in chrono:
        by_supplier[r.supplier_id].append(r)

    supplier_count = len(by_supplier)
    if supplier_count >= 2:
        price_diff_paise = highest_row.normalized_unit_price_paise - best_row.normalized_unit_price_paise
        if best_row.normalized_unit_price_paise > 0:
            pct_diff = (
                (Decimal(price_diff_paise) / Decimal(best_row.normalized_unit_price_paise)) * Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            pct_diff = Decimal("0.00")
    else:
        price_diff_paise = 0
        pct_diff = Decimal("0.00")

    is_meaningful = (
        supplier_count >= 2
        and price_diff_paise >= min_gap_paise
        and float(pct_diff) >= min_gap_pct
    )

    best_std_rate, std_label = compute_standard_base_rate(
        canonical_unit_key,
        best_row.normalized_unit_price_paise,
    )

    summary = ProductPriceComparisonSummary(
        product_id=product.id,
        sku_code=product.sku_code,
        product_name=product.name,
        brand=product.brand,
        category=product.category,
        pack_size_label=product.pack_size_label,
        canonical_unit_key=canonical_unit_key,
        standard_base_unit_label=std_label,
        supplier_count=supplier_count,
        purchase_count=len(comparable),
        excluded_count=len(excluded),
        latest_rate_paise=latest_row.normalized_unit_price_paise,
        latest_supplier_name=latest_row.supplier.name,
        latest_purchase_date=latest_row.purchase_date,
        best_historical_rate_paise=best_row.normalized_unit_price_paise,
        best_supplier_name=best_row.supplier.name,
        best_purchase_date=best_row.purchase_date,
        best_standard_base_rate_paise=best_std_rate,
        highest_historical_rate_paise=highest_row.normalized_unit_price_paise,
        highest_supplier_name=highest_row.supplier.name,
        average_historical_rate_paise=avg_rate_paise,
        price_diff_paise=price_diff_paise,
        pct_diff=pct_diff,
        is_meaningful_gap=is_meaningful,
    )

    supplier_summaries: List[SupplierRateSummary] = []
    for sup_id, sup_rows in by_supplier.items():
        sup_latest = sup_rows[-1]
        sup_best = min(sup_rows, key=lambda r: r.normalized_unit_price_paise)
        sup_qty = sum((Decimal(r.normalized_quantity) for r in sup_rows), Decimal("0"))
        sup_spend = sum(r.net_amount_paise for r in sup_rows)
        sup_avg = (
            int((Decimal(sup_spend) / sup_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            if sup_qty > 0
            else sup_latest.normalized_unit_price_paise
        )
        supplier_summaries.append(
            SupplierRateSummary(
                supplier_id=sup_id,
                supplier_name=sup_latest.supplier.name,
                latest_rate_paise=sup_latest.normalized_unit_price_paise,
                best_rate_paise=sup_best.normalized_unit_price_paise,
                average_rate_paise=sup_avg,
                purchase_count=len(sup_rows),
                last_purchase_date=sup_latest.purchase_date,
                total_normalized_quantity=sup_qty.quantize(Decimal("0.001")),
            )
        )
    supplier_summaries.sort(key=lambda s: s.best_rate_paise)

    trend = [
        PriceTrendPoint(
            purchase_date=r.purchase_date,
            supplier_id=r.supplier_id,
            supplier_name=r.supplier.name,
            unit_price_paise=r.normalized_unit_price_paise,
            invoice_number=r.invoice.invoice_number,
        )
        for r in chrono
    ]

    return summary, supplier_summaries, trend, excluded_infos


def build_price_comparison_list(
    db: Session,
    *,
    lookback_days: int = 90,
    min_gap_pct: float = 2.0,
    min_gap_paise: int = 100,
    search: Optional[str] = None,
    reference_date: Optional[date] = None,
    store_id: Optional[int] = None,
) -> ProductPriceComparisonListResponse:
    cutoff = (reference_date or _ist_today()) - timedelta(days=lookback_days)
    stmt = (
        select(Purchase)
        .join(Product, Purchase.product_id == Product.id)
        .options(
            selectinload(Purchase.product),
            selectinload(Purchase.supplier),
            selectinload(Purchase.invoice),
        )
        .where(Purchase.purchase_date >= cutoff)
    )
    if store_id is not None:
        stmt = stmt.where(Purchase.store_id == store_id)
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            func.lower(Product.name).like(q) | func.lower(Product.sku_code).like(q)
        )

    rows = list(db.scalars(stmt).all())
    grouped: Dict[Tuple[int, str], List[Purchase]] = defaultdict(list)
    for r in rows:
        grouped[(r.product_id, r.canonical_unit_key)].append(r)

    items: List[ProductPriceComparisonSummary] = []
    total_excluded = 0

    for (_pid, unit_key), group_rows in grouped.items():
        total_excluded += sum(1 for r in group_rows if not r.is_comparable)
        built = _summarize_product_group(
            product=group_rows[0].product,
            canonical_unit_key=unit_key,
            rows=group_rows,
            min_gap_pct=min_gap_pct,
            min_gap_paise=min_gap_paise,
        )
        if built is not None:
            items.append(built[0])

    # Sort multi-supplier meaningful gaps first, then by percentage difference descending
    items.sort(
        key=lambda x: (x.is_meaningful_gap, x.supplier_count >= 2, float(x.pct_diff), x.purchase_count),
        reverse=True,
    )

    return ProductPriceComparisonListResponse(
        items=items,
        lookback_days=lookback_days,
        min_gap_pct=min_gap_pct,
        total_excluded_records=total_excluded,
        disclaimer=HISTORICAL_DISCLAIMER,
    )


def build_product_intelligence_detail(
    db: Session,
    *,
    product_id: int,
    lookback_days: int = 90,
    min_gap_pct: float = 2.0,
    min_gap_paise: int = 100,
    reference_date: Optional[date] = None,
    store_id: Optional[int] = None,
) -> ProductPriceIntelligenceDetail:
    p_stmt = select(Product).where(Product.id == product_id)
    if store_id is not None:
        p_stmt = p_stmt.where(Product.store_id == store_id)
    product = db.scalar(p_stmt)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    cutoff = (reference_date or _ist_today()) - timedelta(days=lookback_days)
    pur_stmt = (
        select(Purchase)
        .options(
            selectinload(Purchase.product),
            selectinload(Purchase.supplier),
            selectinload(Purchase.invoice),
        )
        .where(
            Purchase.product_id == product_id,
            Purchase.canonical_unit_key == product.canonical_unit_key,
            Purchase.purchase_date >= cutoff,
        )
    )
    if store_id is not None:
        pur_stmt = pur_stmt.where(Purchase.store_id == store_id)
    rows = list(db.scalars(pur_stmt).all())

    built = _summarize_product_group(
        product=product,
        canonical_unit_key=product.canonical_unit_key,
        rows=rows,
        min_gap_pct=min_gap_pct,
        min_gap_paise=min_gap_paise,
    )
    if built is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No comparable verified purchases found for this product in the selected window.",
        )

    summary, suppliers, trend, excluded_infos = built
    return ProductPriceIntelligenceDetail(
        summary=summary,
        suppliers=suppliers,
        trend=trend,
        excluded_purchases=excluded_infos,
        disclaimer=HISTORICAL_DISCLAIMER,
    )


def build_dashboard_overview(
    db: Session,
    *,
    lookback_days: int = 30,
    min_gap_pct: float = 2.0,
    min_gap_paise: int = 100,
    reference_date: Optional[date] = None,
    store_id: Optional[int] = None,
) -> DashboardOverviewResponse:
    cutoff = (reference_date or _ist_today()) - timedelta(days=lookback_days)

    # Invoice counts
    inv_q = select(Invoice.status, func.count())
    if store_id is not None:
        inv_q = inv_q.where(Invoice.store_id == store_id)
    invoice_counts_rows = db.execute(inv_q.group_by(Invoice.status)).all()
    status_map = {st: int(cnt) for st, cnt in invoice_counts_rows}
    total_invoices = sum(status_map.values())
    pending_review = status_map.get(InvoiceStatus.PENDING_REVIEW, 0)
    posted_invoices = status_map.get(InvoiceStatus.POSTED, 0) + status_map.get(
        InvoiceStatus.APPROVED, 0
    )

    sup_q = select(func.count()).select_from(Supplier).where(Supplier.is_active.is_(True))
    prod_q = select(func.count()).select_from(Product).where(Product.is_active.is_(True))
    if store_id is not None:
        sup_q = sup_q.where(Supplier.store_id == store_id)
        prod_q = prod_q.where(Product.store_id == store_id)
    active_suppliers_count = int(db.scalar(sup_q) or 0)
    tracked_products_count = int(db.scalar(prod_q) or 0)

    # Verified purchases inside lookback window
    wp_stmt = (
        select(Purchase)
        .options(
            selectinload(Purchase.product),
            selectinload(Purchase.supplier),
            selectinload(Purchase.invoice),
        )
        .where(Purchase.purchase_date >= cutoff)
        .order_by(Purchase.purchase_date.asc(), Purchase.id.asc())
    )
    if store_id is not None:
        wp_stmt = wp_stmt.where(Purchase.store_id == store_id)
    window_purchases = list(db.scalars(wp_stmt).all())

    total_verified_paise = sum(p.net_amount_paise for p in window_purchases)

    # Daily spend trend
    by_day: Dict[date, Tuple[int, int]] = defaultdict(lambda: (0, 0))
    for p in window_purchases:
        cur_spend, cur_cnt = by_day[p.purchase_date]
        by_day[p.purchase_date] = (cur_spend + p.net_amount_paise, cur_cnt + 1)

    spend_trend = [
        SpendTrendPoint(date=dt, spend_paise=vals[0], purchase_count=vals[1])
        for dt, vals in sorted(by_day.items(), key=lambda x: x[0])
    ]

    # Price comparisons inside same lookback window
    comparisons = build_price_comparison_list(
        db,
        lookback_days=lookback_days,
        min_gap_pct=min_gap_pct,
        min_gap_paise=min_gap_paise,
        reference_date=reference_date,
    )

    best_wins_by_sup_name: Dict[str, int] = defaultdict(int)
    compared_count_by_sup_name: Dict[str, int] = defaultdict(int)
    meaningful_diffs: List[MeaningfulPriceDiffOut] = []

    for item in comparisons.items:
        if item.supplier_count >= 2:
            best_wins_by_sup_name[item.best_supplier_name] += 1
            # Count unique multi-supplier SKUs involved
            compared_count_by_sup_name[item.best_supplier_name] += 1
            if item.highest_supplier_name != item.best_supplier_name:
                compared_count_by_sup_name[item.highest_supplier_name] += 1

        if item.is_meaningful_gap:
            meaningful_diffs.append(
                MeaningfulPriceDiffOut(
                    product_id=item.product_id,
                    product_name=item.product_name,
                    pack_size_label=item.pack_size_label,
                    high_supplier_name=item.highest_supplier_name,
                    low_supplier_name=item.best_supplier_name,
                    high_rate_paise=item.highest_historical_rate_paise,
                    low_rate_paise=item.best_historical_rate_paise,
                    price_diff_paise=item.price_diff_paise,
                    pct_diff=item.pct_diff,
                    latest_purchase_date=item.latest_purchase_date,
                )
            )

    # Supplier insights aggregated from window purchases + invoice counts
    sup_spend: Dict[int, Tuple[str, int]] = {}
    sup_invoice_ids: Dict[int, set[int]] = defaultdict(set)
    for p in window_purchases:
        cur_name, cur_total = sup_spend.get(p.supplier_id, (p.supplier.name, 0))
        sup_spend[p.supplier_id] = (cur_name, cur_total + p.net_amount_paise)
        sup_invoice_ids[p.supplier_id].add(p.invoice_id)

    supplier_insights = [
        SupplierInsightOut(
            supplier_id=sid,
            supplier_name=sname,
            verified_invoices_count=len(sup_invoice_ids[sid]),
            total_spend_paise=spend,
            best_rate_wins=best_wins_by_sup_name.get(sname, 0),
            compared_products_count=compared_count_by_sup_name.get(sname, 0),
        )
        for sid, (sname, spend) in sorted(
            sup_spend.items(), key=lambda x: x[1][1], reverse=True
        )[:6]
    ]

    return DashboardOverviewResponse(
        lookback_days=lookback_days,
        total_verified_purchases_paise=total_verified_paise,
        total_verified_purchases_count=len(window_purchases),
        total_invoices_processed=total_invoices,
        pending_review_invoices=pending_review,
        posted_invoices_count=posted_invoices,
        active_suppliers_count=active_suppliers_count,
        tracked_products_count=tracked_products_count,
        spend_trend=spend_trend,
        supplier_insights=supplier_insights,
        meaningful_price_differences=meaningful_diffs[:5],
        disclaimer=HISTORICAL_DISCLAIMER,
    )


def build_business_forecast(
    db: Session,
    *,
    lookback_days: int = 30,
    horizon_days: int = 30,
    store_id: Optional[int] = None,
) -> dict[str, object]:
    """Project near-term wholesale spend & restock cadence strictly from verified purchases."""
    cutoff = _ist_today() - timedelta(days=lookback_days)
    f_stmt = (
        select(Purchase)
        .where(Purchase.purchase_date >= cutoff)
        .options(selectinload(Purchase.product))
        .order_by(Purchase.purchase_date.asc())
    )
    if store_id is not None:
        f_stmt = f_stmt.where(Purchase.store_id == store_id)
    rows = list(db.scalars(f_stmt).all())

    total_spend_paise = sum(p.net_amount_paise for p in rows)
    daily_avg_paise = int(round(total_spend_paise / max(1, lookback_days)))
    weekly_run_rate_paise = daily_avg_paise * 7
    projected_spend_paise = daily_avg_paise * horizon_days

    cat_spend: Dict[str, int] = defaultdict(int)
    sku_stats: Dict[int, dict[str, object]] = {}
    for p in rows:
        cat = (p.product.category if p.product and p.product.category else "Uncategorized")
        cat_spend[cat] += p.net_amount_paise
        entry = sku_stats.setdefault(
            p.product_id,
            {
                "product_id": p.product_id,
                "sku_code": p.product.sku_code if p.product else "",
                "product_name": p.product.name if p.product else f"SKU #{p.product_id}",
                "order_count": 0,
                "total_spend_paise": 0,
                "dates": [],
            },
        )
        entry["order_count"] = int(entry["order_count"]) + 1
        entry["total_spend_paise"] = int(entry["total_spend_paise"]) + p.net_amount_paise
        entry["dates"].append(p.purchase_date)

    top_categories = [
        {"category": cat, "spend_paise": spend}
        for cat, spend in sorted(cat_spend.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    restock_candidates = []
    for entry in sorted(
        sku_stats.values(),
        key=lambda x: (int(x["order_count"]), int(x["total_spend_paise"])),
        reverse=True,
    )[:5]:
        dates = sorted(set(entry["dates"]))
        if len(dates) >= 2:
            span_days = max(1, (dates[-1] - dates[0]).days)
            avg_cadence_days = round(span_days / (len(dates) - 1), 1)
        else:
            avg_cadence_days = float(lookback_days)
        restock_candidates.append(
            {
                "product_id": entry["product_id"],
                "sku_code": entry["sku_code"],
                "product_name": entry["product_name"],
                "order_count": entry["order_count"],
                "total_spend_paise": entry["total_spend_paise"],
                "avg_cadence_days": avg_cadence_days,
                "last_purchase_date": dates[-1].isoformat(),
            }
        )

    return {
        "lookback_days": lookback_days,
        "horizon_days": horizon_days,
        "historical_spend_paise": total_spend_paise,
        "daily_avg_paise": daily_avg_paise,
        "weekly_run_rate_paise": weekly_run_rate_paise,
        "projected_spend_paise": projected_spend_paise,
        "top_categories": top_categories,
        "restock_candidates": restock_candidates,
        "basis": f"Projected from {len(rows)} verified purchase entries over the last {lookback_days} days.",
    }
