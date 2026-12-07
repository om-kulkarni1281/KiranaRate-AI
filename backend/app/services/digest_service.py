"""Weekly business digest & enhanced review-only reorder recommendations."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus, PriceAlert, Product, Purchase, Supplier
from app.services.khata_intel import build_khata_aging


def build_smart_reorder_recommendations(
    db: Session,
    *,
    store_id: Optional[int],
    lookback_days: int = 90,
) -> Dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    cutoff = today - timedelta(days=lookback_days)

    stmt = (
        select(Purchase, Product.name, Product.sku_code, Product.pack_size_label, Product.pack_unit)
        .join(Product, Purchase.product_id == Product.id)
        .where(Purchase.purchase_date >= cutoff)
    )
    if store_id is not None:
        stmt = stmt.where(Purchase.store_id == store_id)

    rows = db.execute(stmt.order_by(Purchase.purchase_date.asc())).all()
    by_product: Dict[int, List[tuple[Purchase, str, str, str, str]]] = defaultdict(list)
    for row in rows:
        by_product[row[0].product_id].append(row)

    recommendations: List[Dict[str, Any]] = []
    for pid, group in by_product.items():
        p0, pname, sku, pack_label, pack_unit = group[0]
        dates = sorted({r[0].purchase_date for r in group})
        order_count = len(group)
        total_qty = sum(float(r[0].quantity) for r in group)
        avg_order_qty = round(total_qty / max(1, order_count), 2)
        last_date = dates[-1]
        days_since_last = max(0, (today - last_date).days)

        if len(dates) >= 2:
            cadence_days = round(max(1.0, (dates[-1] - dates[0]).days / (len(dates) - 1)), 1)
        else:
            cadence_days = 14.0

        confidence = "HIGH" if order_count >= 4 else "MEDIUM" if order_count >= 2 else "LOW"
        due_ratio = days_since_last / max(1.0, cadence_days)
        if due_ratio < 0.75:
            continue

        urgency = "URGENT" if due_ratio >= 1.2 else "DUE_SOON"
        recommendations.append(
            {
                "product_id": pid,
                "sku_code": sku,
                "product_name": pname,
                "pack_size_label": pack_label,
                "unit": p0.unit,
                "order_count": order_count,
                "last_purchase_date": last_date.isoformat(),
                "days_since_last_order": days_since_last,
                "avg_cadence_days": cadence_days,
                "suggested_quantity": avg_order_qty,
                "confidence": confidence,
                "urgency": urgency,
                "reasoning": (
                    f"Ordered {order_count} time(s) in {lookback_days}d (avg qty {avg_order_qty} {p0.unit} "
                    f"every ~{cadence_days}d); last ordered {days_since_last}d ago."
                ),
            }
        )

    recommendations.sort(key=lambda r: (r["urgency"] == "URGENT", r["days_since_last_order"]), reverse=True)
    return {
        "lookback_days": lookback_days,
        "auto_order_enabled": False,
        "review_notice": "Review-only reorder suggestions based on historical purchase cadence. Orders are never placed automatically.",
        "items": recommendations[:20],
    }


def build_weekly_business_digest(
    db: Session,
    *,
    store_id: Optional[int],
) -> Dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    week_ago = today - timedelta(days=7)

    spend_stmt = select(func.coalesce(func.sum(Purchase.net_amount_paise), 0)).where(
        Purchase.purchase_date >= week_ago
    )
    if store_id is not None:
        spend_stmt = spend_stmt.where(Purchase.store_id == store_id)
    weekly_spend_paise = int(db.scalar(spend_stmt) or 0)

    pend_stmt = select(func.count(Invoice.id)).where(Invoice.status == InvoiceStatus.PENDING_REVIEW)
    if store_id is not None:
        pend_stmt = pend_stmt.where(Invoice.store_id == store_id)
    pending_review_count = int(db.scalar(pend_stmt) or 0)

    # Top price increases in last 7 days
    alert_stmt = (
        select(PriceAlert, Product.name, Supplier.name)
        .join(Product, PriceAlert.product_id == Product.id)
        .outerjoin(Supplier, PriceAlert.high_supplier_id == Supplier.id)
        .where(PriceAlert.created_at >= datetime.combine(week_ago, datetime.min.time(), tzinfo=timezone.utc))
        .order_by(PriceAlert.pct_diff.desc())
        .limit(5)
    )
    if store_id is not None:
        alert_stmt = alert_stmt.where(PriceAlert.store_id == store_id)

    top_increases = []
    comparable_spread_paise = 0
    for alert, pname, sname in db.execute(alert_stmt).all():
        diff = int(alert.price_diff_paise or 0)
        comparable_spread_paise += max(0, diff)
        top_increases.append(
            {
                "product_name": pname,
                "supplier_name": sname or "Supplier",
                "delta_paise": diff,
                "delta_pct": float(alert.pct_diff or 0),
            }
        )

    khata = build_khata_aging(db, store_id=store_id, as_of=today)
    reorders = build_smart_reorder_recommendations(db, store_id=store_id)

    return {
        "period_start": week_ago.isoformat(),
        "period_end": today.isoformat(),
        "total_spend_paise": weekly_spend_paise,
        "pending_review_invoices": pending_review_count,
        "outstanding_khata_paise": khata["total_outstanding_paise"],
        "overdue_khata_paise": khata["overdue_paise"],
        "historical_comparable_spread_paise": comparable_spread_paise,
        "top_price_increases": top_increases,
        "reorder_recommendations": reorders["items"][:5],
        "disclaimer": (
            "Price comparisons and potential spread are computed strictly from historical recorded invoices, "
            "not live supplier quotes, and do not guarantee future savings."
        ),
    }
