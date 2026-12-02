"""Intelligent Price Alert generation from verified comparable Purchase records."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.models import (
    AlertStatus,
    AlertTriggerType,
    PriceAlert,
    Product,
    Purchase,
)
from app.services.procurement_intel import HISTORICAL_DISCLAIMER
from app.services.telegram_linking import get_active_owner_and_preference


def _alert_dedup_key(
    *,
    alert_type: AlertTriggerType,
    product_id: int,
    trigger_purchase_id: int,
    high_supplier_id: int,
    low_supplier_id: int,
    high_rate_paise: int,
    low_rate_paise: int,
) -> str:
    raw = (
        f"{alert_type.value}:{product_id}:{trigger_purchase_id}:"
        f"{high_supplier_id}:{low_supplier_id}:{high_rate_paise}:{low_rate_paise}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _format_inr(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"


def _pct_difference(diff_paise: int, base_paise: int) -> Decimal:
    if base_paise <= 0 or diff_paise <= 0:
        return Decimal("0.00")
    return (
        (Decimal(diff_paise) / Decimal(base_paise)) * Decimal("100")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _create_alert_if_unique(db: Session, alert: PriceAlert) -> Optional[PriceAlert]:
    existing = db.scalar(select(PriceAlert).where(PriceAlert.dedup_key == alert.dedup_key))
    if existing is not None:
        return None
    try:
        with db.begin_nested():
            db.add(alert)
            db.flush()
        return alert
    except IntegrityError:
        return None


def evaluate_price_alerts_for_purchases(
    db: Session,
    *,
    purchase_ids: Sequence[int],
    cfg: Settings,
    lookback_days: Optional[int] = None,
    min_gap_pct: Optional[float] = None,
    min_gap_paise: Optional[int] = None,
) -> List[PriceAlert]:
    """Evaluate newly verified purchases and persist idempotent PriceAlert rows."""
    if not purchase_ids:
        return []

    owner_bundle = get_active_owner_and_preference(db, cfg)
    eff_min_pct = (
        float(min_gap_pct)
        if min_gap_pct is not None
        else (float(owner_bundle[1].min_price_diff_pct) if owner_bundle else cfg.price_alert_min_gap_pct)
    )
    eff_min_paise = (
        int(min_gap_paise)
        if min_gap_paise is not None
        else (owner_bundle[1].min_price_diff_paise if owner_bundle else cfg.price_alert_min_gap_paise)
    )
    eff_lookback = lookback_days if lookback_days is not None else cfg.price_alert_lookback_days

    new_purchases = list(
        db.scalars(
            select(Purchase)
            .options(selectinload(Purchase.product), selectinload(Purchase.supplier))
            .where(Purchase.id.in_(list(purchase_ids)))
            .order_by(Purchase.id.asc())
        ).all()
    )

    created_alerts: List[PriceAlert] = []

    for trigger in new_purchases:
        # Strict rule: never compare ambiguous bulk containers or mismatched units
        if not trigger.is_comparable or trigger.product is None or trigger.supplier is None:
            continue

        cutoff = trigger.purchase_date - timedelta(days=eff_lookback)
        peer_filters = [
            Purchase.product_id == trigger.product_id,
            Purchase.canonical_unit_key == trigger.canonical_unit_key,
            Purchase.is_comparable.is_(True),
            Purchase.purchase_date >= cutoff,
            Purchase.purchase_date <= trigger.purchase_date,
            Purchase.id != trigger.id,
        ]
        if trigger.store_id is not None:
            peer_filters.append(Purchase.store_id == trigger.store_id)
        peers = list(
            db.scalars(
                select(Purchase)
                .options(selectinload(Purchase.supplier))
                .where(*peer_filters)
                .order_by(Purchase.purchase_date.asc(), Purchase.id.asc())
            ).all()
        )
        if not peers:
            continue

        product: Product = trigger.product
        emitted_supplier_gap = False

        # 1. Cross-supplier meaningful historical price difference
        other_supplier_peers = [p for p in peers if p.supplier_id != trigger.supplier_id]
        if other_supplier_peers:
            best_other = min(
                other_supplier_peers,
                key=lambda r: (r.normalized_unit_price_paise, r.purchase_date, r.id),
            )
            worst_other = max(
                other_supplier_peers,
                key=lambda r: (r.normalized_unit_price_paise, r.purchase_date, r.id),
            )

            pair: Optional[Tuple[Purchase, Purchase]] = None
            if trigger.normalized_unit_price_paise > best_other.normalized_unit_price_paise:
                pair = (trigger, best_other)
            elif worst_other.normalized_unit_price_paise > trigger.normalized_unit_price_paise:
                pair = (worst_other, trigger)

            if pair is not None:
                high_p, low_p = pair
                diff_paise = high_p.normalized_unit_price_paise - low_p.normalized_unit_price_paise
                pct_diff = _pct_difference(diff_paise, low_p.normalized_unit_price_paise)
                if diff_paise >= eff_min_paise and float(pct_diff) >= eff_min_pct:
                    emitted_supplier_gap = True
                    explanation = (
                        f"Verified historical invoices for {product.name} ({product.pack_size_label}) show "
                        f"{high_p.supplier.name} recorded {_format_inr(high_p.normalized_unit_price_paise)}/"
                        f"{trigger.canonical_unit_key} on {high_p.purchase_date.isoformat()} versus "
                        f"{low_p.supplier.name} at {_format_inr(low_p.normalized_unit_price_paise)}/"
                        f"{trigger.canonical_unit_key} on {low_p.purchase_date.isoformat()} — "
                        f"a {_format_inr(diff_paise)} ({pct_diff:.2f}%) difference. "
                        f"{HISTORICAL_DISCLAIMER}"
                    )
                    dedup_key = _alert_dedup_key(
                        alert_type=AlertTriggerType.SUPPLIER_GAP,
                        product_id=product.id,
                        trigger_purchase_id=trigger.id,
                        high_supplier_id=high_p.supplier_id,
                        low_supplier_id=low_p.supplier_id,
                        high_rate_paise=high_p.normalized_unit_price_paise,
                        low_rate_paise=low_p.normalized_unit_price_paise,
                    )
                    created = _create_alert_if_unique(
                        db,
                        PriceAlert(
                            store_id=trigger.store_id,
                            dedup_key=dedup_key,
                            alert_type=AlertTriggerType.SUPPLIER_GAP.value,
                            product_id=product.id,
                            trigger_purchase_id=trigger.id,
                            high_supplier_id=high_p.supplier_id,
                            low_supplier_id=low_p.supplier_id,
                            canonical_unit_key=trigger.canonical_unit_key,
                            high_unit_price_paise=high_p.normalized_unit_price_paise,
                            low_unit_price_paise=low_p.normalized_unit_price_paise,
                            baseline_unit_price_paise=None,
                            price_diff_paise=diff_paise,
                            pct_diff=pct_diff,
                            high_purchase_date=high_p.purchase_date,
                            low_purchase_date=low_p.purchase_date,
                            explanation=explanation,
                            status=AlertStatus.OPEN,
                        ),
                    )
                    if created is not None:
                        created_alerts.append(created)

        # 2. Historical rate deviation / configured threshold crossing vs weighted historical avg
        if not emitted_supplier_gap:
            total_net = sum(p.net_amount_paise for p in peers)
            total_qty = sum((Decimal(p.normalized_quantity) for p in peers), Decimal("0"))
            hist_avg_paise = (
                int((Decimal(total_net) / total_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                if total_qty > 0
                else peers[-1].normalized_unit_price_paise
            )
            hist_best = min(
                peers,
                key=lambda r: (r.normalized_unit_price_paise, r.purchase_date, r.id),
            )
            diff_vs_avg = trigger.normalized_unit_price_paise - hist_avg_paise
            if diff_vs_avg > 0 and hist_avg_paise > 0:
                pct_vs_avg = _pct_difference(diff_vs_avg, hist_avg_paise)
                if diff_vs_avg >= eff_min_paise and float(pct_vs_avg) >= eff_min_pct:
                    trigger_type = (
                        AlertTriggerType.HISTORICAL_SPIKE
                        if float(pct_vs_avg) >= max(eff_min_pct, 5.0)
                        else AlertTriggerType.THRESHOLD_CROSSED
                    )
                    explanation = (
                        f"New verified purchase for {product.name} ({product.pack_size_label}) from "
                        f"{trigger.supplier.name} at {_format_inr(trigger.normalized_unit_price_paise)}/"
                        f"{trigger.canonical_unit_key} on {trigger.purchase_date.isoformat()} exceeds "
                        f"the prior {eff_lookback}-day historical average ({_format_inr(hist_avg_paise)}/"
                        f"{trigger.canonical_unit_key}, lowest {hist_best.supplier.name} on "
                        f"{hist_best.purchase_date.isoformat()}) by {_format_inr(diff_vs_avg)} ({pct_vs_avg:.2f}%). "
                        f"{HISTORICAL_DISCLAIMER}"
                    )
                    dedup_key = _alert_dedup_key(
                        alert_type=trigger_type,
                        product_id=product.id,
                        trigger_purchase_id=trigger.id,
                        high_supplier_id=trigger.supplier_id,
                        low_supplier_id=hist_best.supplier_id,
                        high_rate_paise=trigger.normalized_unit_price_paise,
                        low_rate_paise=hist_avg_paise,
                    )
                    created = _create_alert_if_unique(
                        db,
                        PriceAlert(
                            store_id=trigger.store_id,
                            dedup_key=dedup_key,
                            alert_type=trigger_type.value,
                            product_id=product.id,
                            trigger_purchase_id=trigger.id,
                            high_supplier_id=trigger.supplier_id,
                            low_supplier_id=hist_best.supplier_id,
                            canonical_unit_key=trigger.canonical_unit_key,
                            high_unit_price_paise=trigger.normalized_unit_price_paise,
                            low_unit_price_paise=hist_avg_paise,
                            baseline_unit_price_paise=hist_avg_paise,
                            price_diff_paise=diff_vs_avg,
                            pct_diff=pct_vs_avg,
                            high_purchase_date=trigger.purchase_date,
                            low_purchase_date=hist_best.purchase_date,
                            explanation=explanation,
                            status=AlertStatus.OPEN,
                        ),
                    )
                    if created is not None:
                        created_alerts.append(created)

    if created_alerts:
        db.commit()
        for al in created_alerts:
            db.refresh(al)

    return created_alerts
