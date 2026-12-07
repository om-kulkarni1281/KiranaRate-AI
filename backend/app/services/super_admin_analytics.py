"""Aggregate analytics, anonymized BI, observability, and forensics queries for Super Admin."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.metrics import runtime_metrics
from app.core.security import login_lockout
from app.models import (
    ExtractionFeedback,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    NotificationLog,
    NotificationStatus,
    Product,
    Purchase,
    SecurityAuditLog,
    Store,
    Supplier,
    User,
)
from app.schemas.super_admin import (
    AiFieldAccuracyOut,
    AnalyticsDailyPoint,
    AnalyticsShopUsageItem,
    BiCategoryCountItem,
    BiProductInsightItem,
    BiRecommendationItem,
    BiShopEngagementItem,
    BiSupplierInsightItem,
    EndpointMetricItem,
    FailedNotificationItem,
    FailedScanItem,
    ForensicsAuditItem,
    LockedIdentifierItem,
    ObservabilityAlertItem,
    PlatformAiIntelligenceResponse,
    PlatformAnalyticsResponse,
    PlatformBusinessIntelligenceResponse,
    PlatformObservabilityResponse,
    PlatformOnboardingResponse,
    SecurityForensicsResponse,
    ShopOnboardingHealthOut,
    SupplierExtractionAccuracyOut,
)
from app.services.platform_config import get_platform_config


def _resolve_date_range(
    range_key: str,
    start_date: Optional[date],
    end_date: Optional[date],
) -> tuple[str, date, date]:
    today = datetime.now(timezone.utc).date()
    norm = (range_key or "30d").strip().lower()
    if norm == "custom" and start_date and end_date:
        lo, hi = (start_date, end_date) if start_date <= end_date else (end_date, start_date)
        # Bound custom range to 365 days max to avoid excessive daily series generation
        if (hi - lo).days > 365:
            lo = hi - timedelta(days=365)
        return "custom", lo, hi
    days = 7 if norm == "7d" else 90 if norm == "90d" else 30
    key = "7d" if days == 7 else "90d" if days == 90 else "30d"
    return key, today - timedelta(days=days - 1), today


def _growth_pct(current: int, previous: int) -> Optional[float]:
    if previous <= 0:
        return 100.0 if current > 0 else 0.0
    return round(((current - previous) / previous) * 100.0, 1)


def build_platform_analytics(
    db: Session,
    *,
    range_key: str = "30d",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> PlatformAnalyticsResponse:
    resolved_key, start_d, end_d = _resolve_date_range(range_key, start_date, end_date)
    start_dt = datetime.combine(start_d, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)

    span_days = max(1, (end_d - start_d).days + 1)
    prev_start_dt = start_dt - timedelta(days=span_days)

    now = datetime.now(timezone.utc)
    today_dt = datetime.combine(now.date(), datetime.min.time(), tzinfo=timezone.utc)
    cutoff_7d = now - timedelta(days=7)
    cutoff_30d = now - timedelta(days=30)

    total_shops = int(db.scalar(select(func.count(Store.id))) or 0)
    active_shops = int(db.scalar(select(func.count(Store.id)).where(Store.is_active.is_(True))) or 0)
    inactive_shops = max(0, total_shops - active_shops)

    total_shop_owners = int(
        db.scalar(select(func.count(User.id)).where(User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]))) or 0
    )
    total_staff = int(db.scalar(select(func.count(User.id)).where(User.role == "STAFF")) or 0)
    total_products = int(db.scalar(select(func.count(Product.id))) or 0)
    total_suppliers = int(db.scalar(select(func.count(Supplier.id))) or 0)

    registrations_today = int(db.scalar(select(func.count(Store.id)).where(Store.created_at >= today_dt)) or 0)
    registrations_7d = int(db.scalar(select(func.count(Store.id)).where(Store.created_at >= cutoff_7d)) or 0)
    registrations_30d = int(db.scalar(select(func.count(Store.id)).where(Store.created_at >= cutoff_30d)) or 0)

    new_reg_in_range = int(
        db.scalar(select(func.count(Store.id)).where(Store.created_at >= start_dt, Store.created_at < end_dt)) or 0
    )
    prev_reg = int(
        db.scalar(select(func.count(Store.id)).where(Store.created_at >= prev_start_dt, Store.created_at < start_dt)) or 0
    )

    total_invoices = int(db.scalar(select(func.count(Invoice.id))) or 0)
    range_status_rows = db.execute(
        select(Invoice.status, func.count(Invoice.id))
        .where(Invoice.created_at >= start_dt, Invoice.created_at < end_dt)
        .group_by(Invoice.status)
    ).all()

    status_dist: Dict[str, int] = {st.value: 0 for st in InvoiceStatus}
    inv_in_range = 0
    inv_succ = 0
    inv_fail = 0
    inv_pend = 0
    for st, cnt in range_status_rows:
        c = int(cnt or 0)
        key = st.value if hasattr(st, "value") else str(st)
        status_dist[key] = c
        inv_in_range += c
        if st in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED, InvoiceStatus.PENDING_REVIEW):
            inv_succ += c
        elif st == InvoiceStatus.SCAN_FAILED:
            inv_fail += c
        elif st in (InvoiceStatus.QUEUED, InvoiceStatus.SCANNING):
            inv_pend += c

    prev_inv = int(
        db.scalar(
            select(func.count(Invoice.id)).where(Invoice.created_at >= prev_start_dt, Invoice.created_at < start_dt)
        )
        or 0
    )

    # Daily store registrations
    reg_daily_rows = db.execute(
        select(func.date(Store.created_at), func.count(Store.id))
        .where(Store.created_at >= start_dt, Store.created_at < end_dt)
        .group_by(func.date(Store.created_at))
    ).all()
    reg_by_day = {str(d): int(c or 0) for d, c in reg_daily_rows if d is not None}

    # Daily invoice breakdown
    inv_daily_rows = db.execute(
        select(func.date(Invoice.created_at), Invoice.status, func.count(Invoice.id))
        .where(Invoice.created_at >= start_dt, Invoice.created_at < end_dt)
        .group_by(func.date(Invoice.created_at), Invoice.status)
    ).all()
    inv_by_day: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "succ": 0, "fail": 0, "pend": 0})
    for d, st, cnt in inv_daily_rows:
        if d is None:
            continue
        ds = str(d)
        c = int(cnt or 0)
        inv_by_day[ds]["total"] += c
        if st in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED, InvoiceStatus.PENDING_REVIEW):
            inv_by_day[ds]["succ"] += c
        elif st == InvoiceStatus.SCAN_FAILED:
            inv_by_day[ds]["fail"] += c
        elif st in (InvoiceStatus.QUEUED, InvoiceStatus.SCANNING):
            inv_by_day[ds]["pend"] += c

    daily_trends: List[AnalyticsDailyPoint] = []
    cur = start_d
    while cur <= end_d:
        ds = cur.isoformat()
        day_inv = inv_by_day[ds]
        daily_trends.append(
            AnalyticsDailyPoint(
                date=ds,
                new_shops=reg_by_day.get(ds, 0),
                invoices_total=day_inv["total"],
                invoices_succeeded=day_inv["succ"],
                invoices_failed=day_inv["fail"],
                invoices_pending=day_inv["pend"],
            )
        )
        cur += timedelta(days=1)

    # Top shops usage comparison in range (N+1 free)
    shop_inv_rows = db.execute(
        select(Invoice.store_id, Invoice.status, func.count(Invoice.id))
        .where(Invoice.store_id.is_not(None), Invoice.created_at >= start_dt, Invoice.created_at < end_dt)
        .group_by(Invoice.store_id, Invoice.status)
    ).all()
    shop_stats: Dict[int, Dict[str, int]] = defaultdict(lambda: {"total": 0, "posted": 0, "failed": 0})
    for sid, st, cnt in shop_inv_rows:
        if sid is None:
            continue
        c = int(cnt or 0)
        shop_stats[sid]["total"] += c
        if st in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED):
            shop_stats[sid]["posted"] += c
        elif st == InvoiceStatus.SCAN_FAILED:
            shop_stats[sid]["failed"] += c

    all_shops = list(db.scalars(select(Store)).all())
    prod_counts = {
        sid: int(c or 0)
        for sid, c in db.execute(
            select(Product.store_id, func.count(Product.id))
            .where(Product.store_id.is_not(None))
            .group_by(Product.store_id)
        ).all()
        if sid is not None
    }
    shop_usage = sorted(
        [
            AnalyticsShopUsageItem(
                shop_id=s.id,
                shop_name=s.name,
                is_active=s.is_active,
                invoice_count=shop_stats[s.id]["total"],
                posted_count=shop_stats[s.id]["posted"],
                failed_count=shop_stats[s.id]["failed"],
                product_count=prod_counts.get(s.id, 0),
            )
            for s in all_shops
        ],
        key=lambda item: (item.invoice_count, item.product_count),
        reverse=True,
    )[:12]

    return PlatformAnalyticsResponse(
        range_key=resolved_key,
        start_date=start_d.isoformat(),
        end_date=end_d.isoformat(),
        total_shops=total_shops,
        active_shops=active_shops,
        inactive_shops=inactive_shops,
        total_shop_owners=total_shop_owners,
        total_staff=total_staff,
        new_registrations_in_range=new_reg_in_range,
        registrations_today=registrations_today,
        registrations_7d=registrations_7d,
        registrations_30d=registrations_30d,
        shop_growth_pct=_growth_pct(new_reg_in_range, prev_reg),
        total_invoices=total_invoices,
        invoices_in_range=inv_in_range,
        successful_invoices_in_range=inv_succ,
        pending_invoices_in_range=inv_pend,
        failed_invoices_in_range=inv_fail,
        invoice_growth_pct=_growth_pct(inv_in_range, prev_inv),
        total_products=total_products,
        total_suppliers=total_suppliers,
        invoice_status_distribution=status_dist,
        daily_trends=daily_trends,
        shop_usage_comparison=shop_usage,
    )


def build_business_intelligence(db: Session) -> PlatformBusinessIntelligenceResponse:
    # 1. Aggregated Product Intelligence (anonymized across shops)
    prod_rows = db.execute(
        select(
            func.coalesce(Product.normalized_name, Product.name).label("pname"),
            func.max(Product.category).label("cat"),
            Product.canonical_unit_key,
            func.count(func.distinct(Purchase.store_id)).label("shop_cnt"),
            func.count(Purchase.id).label("purch_cnt"),
            func.coalesce(func.sum(Purchase.normalized_quantity), 0).label("tot_qty"),
            func.min(Purchase.normalized_unit_price_paise).label("min_rate"),
            func.avg(Purchase.normalized_unit_price_paise).label("avg_rate"),
            func.max(Purchase.normalized_unit_price_paise).label("max_rate"),
        )
        .join(Product, Purchase.product_id == Product.id)
        .group_by(func.coalesce(Product.normalized_name, Product.name), Product.canonical_unit_key)
        .order_by(func.count(Purchase.id).desc())
        .limit(12)
    ).all()

    top_products: List[BiProductInsightItem] = []
    for pname, cat, unit_key, shop_cnt, purch_cnt, tot_qty, min_r, avg_r, max_r in prod_rows:
        min_i = int(min_r or 0)
        max_i = int(max_r or 0)
        avg_i = int(round(float(avg_r or 0)))
        spread_pct = round(((max_i - min_i) / min_i) * 100.0, 1) if min_i > 0 else None
        top_products.append(
            BiProductInsightItem(
                product_name=str(pname),
                category=str(cat) if cat else "Uncategorized",
                canonical_unit_key=str(unit_key),
                shop_count=int(shop_cnt or 0),
                purchase_count=int(purch_cnt or 0),
                total_quantity=round(float(tot_qty or 0), 2),
                min_historical_rate_paise=min_i,
                avg_historical_rate_paise=avg_i,
                max_historical_rate_paise=max_i,
                price_movement_pct=spread_pct,
            )
        )

    # 2. Category Distribution
    cat_rows = db.execute(
        select(
            func.coalesce(Product.category, "Uncategorized").label("cat"),
            func.count(func.distinct(Product.id)),
            func.count(Purchase.id),
        )
        .outerjoin(Purchase, Purchase.product_id == Product.id)
        .group_by(func.coalesce(Product.category, "Uncategorized"))
        .order_by(func.count(Purchase.id).desc(), func.count(func.distinct(Product.id)).desc())
        .limit(10)
    ).all()
    category_distribution = [
        BiCategoryCountItem(
            category=str(cat or "Uncategorized"),
            sku_count=int(sku_cnt or 0),
            purchase_count=int(p_cnt or 0),
        )
        for cat, sku_cnt, p_cnt in cat_rows
    ]

    # 3. Anonymized Supplier Intelligence
    sup_rows = db.execute(
        select(
            Supplier.normalized_name,
            func.count(func.distinct(Purchase.store_id)).label("shop_cnt"),
            func.count(Purchase.id).label("purch_cnt"),
            func.count(func.distinct(Purchase.invoice_id)).label("inv_cnt"),
            func.min(Purchase.normalized_unit_price_paise).label("min_r"),
            func.max(Purchase.normalized_unit_price_paise).label("max_r"),
        )
        .join(Supplier, Purchase.supplier_id == Supplier.id)
        .group_by(Supplier.normalized_name)
        .order_by(func.count(Purchase.id).desc())
        .limit(10)
    ).all()
    top_suppliers: List[BiSupplierInsightItem] = []
    for norm_name, shop_cnt, purch_cnt, inv_cnt, min_r, max_r in sup_rows:
        min_i = int(min_r or 0)
        max_i = int(max_r or 0)
        var_pct = round(((max_i - min_i) / min_i) * 100.0, 1) if min_i > 0 else None
        top_suppliers.append(
            BiSupplierInsightItem(
                supplier_label=str(norm_name).title(),
                shop_count=int(shop_cnt or 0),
                purchase_count=int(purch_cnt or 0),
                invoice_count=int(inv_cnt or 0),
                avg_price_variation_pct=var_pct,
            )
        )

    # 4. Anonymized Shop Performance & Declining Activity
    now = datetime.now(timezone.utc)
    recent_14 = now - timedelta(days=14)
    prev_28 = now - timedelta(days=28)

    stores = list(db.scalars(select(Store).order_by(Store.id.asc())).all())
    owners_telegram = {
        u.store_id: bool((u.telegram_chat_id or "").strip())
        for u in db.scalars(
            select(User).where(User.store_id.is_not(None), User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]))
        ).all()
        if u.store_id is not None
    }
    inv_all_rows = db.execute(
        select(Invoice.store_id, Invoice.status, Invoice.created_at)
        .where(Invoice.store_id.is_not(None))
    ).all()

    shop_agg: Dict[int, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "posted": 0, "recent14": 0, "prev14": 0}
    )
    for sid, st, created_at in inv_all_rows:
        if sid is None:
            continue
        shop_agg[sid]["total"] += 1
        if st in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED):
            shop_agg[sid]["posted"] += 1
        if created_at is not None:
            c_dt = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
            if c_dt >= recent_14:
                shop_agg[sid]["recent14"] += 1
            elif c_dt >= prev_28:
                shop_agg[sid]["prev14"] += 1

    shop_engagement: List[BiShopEngagementItem] = []
    declining_count = 0
    telegram_linked_shops = 0
    for s in stores:
        agg = shop_agg[s.id]
        tg_ok = owners_telegram.get(s.id, False)
        if tg_ok:
            telegram_linked_shops += 1
        tot = agg["total"]
        posted_rate = round((agg["posted"] / tot) * 100.0, 1) if tot > 0 else 0.0
        r14 = agg["recent14"]
        p14 = agg["prev14"]
        if not s.is_active:
            trend = "INACTIVE"
        elif p14 > 0 and r14 < p14:
            trend = "DECLINING"
            declining_count += 1
        elif r14 > p14:
            trend = "GROWING"
        else:
            trend = "STEADY"
        shop_engagement.append(
            BiShopEngagementItem(
                shop_ref=f"Shop #{s.id}",
                is_active=s.is_active,
                invoices_recent_14d=r14,
                invoices_prev_14d=p14,
                total_invoices=tot,
                posted_rate_pct=posted_rate,
                telegram_connected=tg_ok,
                trend=trend,
            )
        )
    shop_engagement.sort(key=lambda x: (x.total_invoices, x.invoices_recent_14d), reverse=True)

    # 5. Data-grounded Recommendations (from actual DB metrics)
    total_lines = int(db.scalar(select(func.count(InvoiceLine.id))) or 0)
    unmapped_lines = int(
        db.scalar(select(func.count(InvoiceLine.id)).where(InvoiceLine.product_id.is_(None))) or 0
    )
    failed_scans_total = int(
        db.scalar(select(func.count(Invoice.id)).where(Invoice.status == InvoiceStatus.SCAN_FAILED)) or 0
    )
    total_invoices = int(db.scalar(select(func.count(Invoice.id))) or 0)
    tg_adoption_pct = round((telegram_linked_shops / len(stores)) * 100.0, 1) if stores else 0.0

    recommendations: List[BiRecommendationItem] = []
    if declining_count > 0:
        recommendations.append(
            BiRecommendationItem(
                id="declining-shops",
                category="Retention",
                severity="ATTENTION",
                title=f"{declining_count} shop(s) show declining 14-day invoice activity",
                summary="Compare recent 14-day scan volume against the prior 14-day window to proactively re-engage shops before churn.",
                metric_context=f"{declining_count} of {len(stores)} shops declining",
            )
        )
    if tg_adoption_pct < 60.0 and stores:
        recommendations.append(
            BiRecommendationItem(
                id="telegram-adoption",
                category="Adoption",
                severity="OPPORTUNITY",
                title="Increase Telegram bill-by-photo onboarding",
                summary="Shops with Telegram linked submit invoices faster. Guided onboarding during first login can lift daily active usage.",
                metric_context=f"{telegram_linked_shops}/{len(stores)} shops linked ({tg_adoption_pct}%)",
            )
        )
    if total_lines > 0 and (unmapped_lines / total_lines) > 0.2:
        unmapped_pct = round((unmapped_lines / total_lines) * 100.0, 1)
        recommendations.append(
            BiRecommendationItem(
                id="sku-matching-gap",
                category="SKU Intelligence",
                severity="OPPORTUNITY",
                title="Unmapped invoice line items indicate SKU catalogue expansion opportunities",
                summary="High share of invoice lines lack a mapped SKU. Encouraging one-click SKU approval builds supplier-specific memory.",
                metric_context=f"{unmapped_lines}/{total_lines} lines unmapped ({unmapped_pct}%)",
            )
        )
    if failed_scans_total > 0 and total_invoices > 0:
        fail_pct = round((failed_scans_total / total_invoices) * 100.0, 1)
        recommendations.append(
            BiRecommendationItem(
                id="scan-failures",
                category="Extraction Quality",
                severity="ATTENTION" if fail_pct >= 5.0 else "INFO",
                title="Monitor Gemini scan failures and guide image capture quality",
                summary="Review failed scans in Advanced Observability and prompt users to upload well-lit, uncropped bills.",
                metric_context=f"{failed_scans_total}/{total_invoices} scans failed ({fail_pct}%)",
            )
        )
    if not recommendations:
        recommendations.append(
            BiRecommendationItem(
                id="healthy-operations",
                category="Operations",
                severity="INFO",
                title="Platform extraction and shop engagement metrics look healthy",
                summary="No declining shop cohorts or elevated extraction failure rates detected in current records.",
                metric_context=f"{len(stores)} shops, {total_invoices} invoices",
            )
        )

    return PlatformBusinessIntelligenceResponse(
        privacy_note="Aggregated, anonymized cross-platform intelligence. Individual shop financial ledgers and customer PII are excluded.",
        price_disclaimer="Historical invoice unit rates recorded in KiranaIQ only — not live market prices or guaranteed savings.",
        top_products=top_products,
        category_distribution=category_distribution,
        top_suppliers=top_suppliers,
        shop_engagement=shop_engagement[:15],
        onboarding_metrics={
            "total_shops": len(stores),
            "telegram_linked_shops": telegram_linked_shops,
            "telegram_adoption_pct": tg_adoption_pct,
            "total_invoice_lines": total_lines,
            "unmapped_invoice_lines": unmapped_lines,
        },
        recommendations=recommendations,
    )


def build_observability_report(db: Session, cfg: Settings) -> PlatformObservabilityResponse:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    db_size_bytes = 0
    wal_size_bytes = 0
    if cfg.v2_database_url.startswith("sqlite:///") and ":memory:" not in cfg.v2_database_url:
        db_file = Path(cfg.v2_database_url.removeprefix("sqlite:///"))
        if db_file.is_file():
            db_size_bytes = db_file.stat().st_size
        wal_file = Path(f"{db_file}-wal")
        if wal_file.is_file():
            wal_size_bytes = wal_file.stat().st_size

    backup_dir = Path("/app/backups") if Path("/app/backups").exists() else cfg.storage_path.parent.parent / "backups"
    bkp_files, bkp_bytes, latest_bkp_at = (0, 0, None)
    if backup_dir.exists():
        files = [p for p in backup_dir.iterdir() if p.is_file()]
        bkp_files = len(files)
        bkp_bytes = sum(p.stat().st_size for p in files)
        if files:
            latest_bkp_at = datetime.fromtimestamp(max(p.stat().st_mtime for p in files), tz=timezone.utc).isoformat()

    snap = runtime_metrics.snapshot()
    api_snap = snap["api"]
    ai_snap = snap["ai"]
    tg_snap = snap["telegram"]
    worker_snap = snap["worker"]

    failed_scans = list(
        db.scalars(
            select(Invoice)
            .where(Invoice.status == InvoiceStatus.SCAN_FAILED)
            .order_by(Invoice.updated_at.desc(), Invoice.id.desc())
            .limit(10)
        ).all()
    )
    scan_store_ids = {inv.store_id for inv in failed_scans if inv.store_id is not None}
    stores_by_id = (
        {s.id: s.name for s in db.scalars(select(Store).where(Store.id.in_(scan_store_ids))).all()}
        if scan_store_ids
        else {}
    )
    failed_notifs = list(
        db.scalars(
            select(NotificationLog)
            .where(NotificationLog.status == NotificationStatus.FAILED)
            .order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc())
            .limit(10)
        ).all()
    )

    invoice_retry_total = int(db.scalar(select(func.coalesce(func.sum(Invoice.retry_count), 0))) or 0)
    telegram_invoices_total = int(
        db.scalar(select(func.count(Invoice.id)).where(Invoice.source == "TELEGRAM")) or 0
    )
    notif_counts = {
        st: int(cnt or 0)
        for st, cnt in db.execute(
            select(NotificationLog.status, func.count(NotificationLog.id)).group_by(NotificationLog.status)
        ).all()
    }

    ai_total = int(ai_snap["calls_total"])
    ai_succ = int(ai_snap["calls_succeeded"])
    ai_fail = int(ai_snap["calls_failed"])
    ai_success_rate = round((ai_succ / ai_total) * 100.0, 1) if ai_total > 0 else None

    # Meaningful threshold-based alerts (avoiding noisy alerts on normal idle state)
    p_cfg = get_platform_config(db, cfg)
    err_rate_thresh = float(p_cfg["observability_api_error_rate_pct"])
    gem_fail_thresh = int(p_cfg["observability_gemini_failure_threshold"])
    tg_stale_mins = int(p_cfg["observability_telegram_stale_minutes"])

    alerts: List[ObservabilityAlertItem] = []
    if not db_ok:
        alerts.append(
            ObservabilityAlertItem(
                id="db-disconnected",
                severity="CRITICAL",
                component="Database",
                title="Database connectivity probe failed",
                detail="SQLite/SQLAlchemy SELECT 1 health check returned an error.",
            )
        )
    req_tot = int(api_snap["total_requests"])
    err_5xx = int(api_snap["error_5xx_count"])
    if req_tot >= 20 and ((err_5xx / req_tot) * 100.0) >= err_rate_thresh:
        alerts.append(
            ObservabilityAlertItem(
                id="high-api-5xx",
                severity="CRITICAL",
                component="API",
                title="Elevated 5xx API error rate",
                detail=f"{err_5xx}/{req_tot} requests returned 5xx (threshold {err_rate_thresh}%).",
            )
        )
    if ai_fail >= gem_fail_thresh:
        alerts.append(
            ObservabilityAlertItem(
                id="gemini-failures",
                severity="WARNING",
                component="Gemini AI",
                title="Repeated Gemini extraction failures",
                detail=f"{ai_fail} failed Gemini calls recorded in current runtime window.",
            )
        )
    if cfg.telegram_polling_enabled and cfg.notification_provider.lower() == "telegram":
        if tg_snap["last_poll_error"]:
            alerts.append(
                ObservabilityAlertItem(
                    id="telegram-poll-error",
                    severity="WARNING",
                    component="Telegram",
                    title="Telegram polling error detected",
                    detail=str(tg_snap["last_poll_error"]),
                )
            )
        elif tg_snap["last_poll_at"]:
            last_poll_dt = datetime.fromisoformat(str(tg_snap["last_poll_at"]))
            if (datetime.now(timezone.utc) - last_poll_dt) > timedelta(minutes=tg_stale_mins):
                alerts.append(
                    ObservabilityAlertItem(
                        id="telegram-poll-stale",
                        severity="WARNING",
                        component="Telegram",
                        title="Telegram polling activity stale",
                        detail=f"No successful poll recorded in the last {tg_stale_mins} minutes.",
                    )
                )
    if worker_snap["last_sweep_error"]:
        alerts.append(
            ObservabilityAlertItem(
                id="worker-sweep-error",
                severity="WARNING",
                component="Background Worker",
                title="Notification sweep worker reported an error",
                detail=str(worker_snap["last_sweep_error"]),
            )
        )
    if cfg.is_production and bkp_files == 0:
        alerts.append(
            ObservabilityAlertItem(
                id="missing-backups",
                severity="WARNING",
                component="Backups",
                title="No backup files found in backup directory",
                detail="Verify the kiranaiq-v2-backup service is running and writing to /app/backups.",
            )
        )

    return PlatformObservabilityResponse(
        backend_status="ok" if db_ok else "degraded",
        database_connected=db_ok,
        ai_provider=cfg.ai_provider,
        gemini_configured=bool((cfg.gemini_api_key or "").strip()),
        gemini_model=cfg.gemini_model,
        notification_provider=cfg.notification_provider,
        telegram_configured=bool((cfg.telegram_bot_token or "").strip()),
        telegram_polling_enabled=bool(cfg.telegram_polling_enabled),
        whatsapp_enabled=bool(cfg.whatsapp_enabled),
        whatsapp_configured=bool(
            (cfg.whatsapp_access_token or "").strip() and (cfg.whatsapp_verify_token or "").strip()
        ),
        sweep_enabled=bool(cfg.notification_sweep_enabled),
        last_sweep_at=worker_snap["last_sweep_at"],
        last_sweep_error=worker_snap["last_sweep_error"],
        api_requests_total=req_tot,
        api_errors_total=err_5xx,
        ai_calls_total=ai_total,
        ai_failures_total=ai_fail,
        recent_failed_scans=[
            FailedScanItem(
                id=inv.id,
                invoice_uid=inv.invoice_uid,
                store_id=inv.store_id,
                shop_name=stores_by_id.get(inv.store_id) if inv.store_id else None,
                error_message=inv.error_message,
                retry_count=inv.retry_count,
                updated_at=inv.updated_at,
            )
            for inv in failed_scans
        ],
        recent_failed_notifications=[
            FailedNotificationItem(
                id=n.id,
                store_id=n.store_id,
                channel=n.channel,
                error_message=n.error_message,
                retry_count=n.retry_count,
                created_at=n.created_at,
            )
            for n in failed_notifs
        ],
        uptime_seconds=int(snap["uptime_seconds"]),
        frontend_status="served",
        database_size_bytes=db_size_bytes,
        wal_size_bytes=wal_size_bytes,
        backup_files_count=bkp_files,
        backup_total_bytes=bkp_bytes,
        latest_backup_at=latest_bkp_at,
        api_4xx_total=int(api_snap["error_4xx_count"]),
        api_avg_ms=float(api_snap["avg_ms"]),
        api_p50_ms=float(api_snap.get("p50_ms", 0.0)),
        api_p95_ms=float(api_snap["p95_ms"]),
        api_max_ms=float(api_snap["max_ms"]),
        slow_endpoints=[EndpointMetricItem(**ep) for ep in api_snap["slow_endpoints"]],
        ai_calls_succeeded=ai_succ,
        ai_success_rate_pct=ai_success_rate,
        ai_avg_latency_ms=ai_snap["avg_latency_ms"],
        ai_last_latency_ms=ai_snap["last_latency_ms"],
        ai_last_error=ai_snap["last_error"],
        ai_error_categories=dict(ai_snap["error_categories"]),
        invoice_retry_total=invoice_retry_total,
        telegram_polls_total=int(tg_snap["polls_total"]),
        telegram_poll_failures=int(tg_snap["poll_failures"]),
        telegram_last_poll_at=tg_snap["last_poll_at"],
        telegram_last_poll_error=tg_snap["last_poll_error"],
        telegram_invoices_total=telegram_invoices_total,
        notifications_sent_total=notif_counts.get(NotificationStatus.SENT, 0)
        + notif_counts.get(NotificationStatus.MOCK_SENT, 0),
        notifications_failed_total=notif_counts.get(NotificationStatus.FAILED, 0),
        notifications_pending_total=notif_counts.get(NotificationStatus.PENDING, 0),
        worker_runs_total=int(worker_snap["runs_total"]),
        worker_failures_total=int(worker_snap["failures_total"]),
        worker_last_duration_ms=worker_snap["last_sweep_duration_ms"],
        alerts=alerts,
    )


def classify_audit_event(event_type: str) -> Tuple[str, str]:
    """Return (severity, outcome) for a SecurityAuditLog event_type."""
    et = (event_type or "").lower()
    if any(k in et for k in ("lockout", "unauthorized", "forbidden", "tamper", "force_logout")):
        return "CRITICAL", "BLOCKED" if "lockout" in et or "unauthorized" in et else "SUCCESS"
    if any(k in et for k in ("failed", "inactive", "reject", "suspended")):
        return "WARNING", "FAILURE"
    if et.startswith("super_admin_"):
        return "WARNING", "SUCCESS"
    return "INFO", "SUCCESS"


def build_security_forensics(
    db: Session,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    user_id: Optional[int] = None,
    store_id: Optional[int] = None,
    event_type: str = "ALL",
    severity: str = "ALL",
    outcome: str = "ALL",
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> SecurityForensicsResponse:
    # Summary counts across all audit logs
    ev_rows = db.execute(
        select(SecurityAuditLog.event_type, func.count(SecurityAuditLog.id)).group_by(SecurityAuditLog.event_type)
    ).all()
    summary = {
        "login_succeeded": 0,
        "login_failed": 0,
        "account_lockouts": 0,
        "unauthorized_attempts": 0,
        "session_revocations": 0,
        "admin_actions": 0,
    }
    for et, cnt in ev_rows:
        c = int(cnt or 0)
        etl = (et or "").lower()
        if etl == "login_succeeded":
            summary["login_succeeded"] += c
        elif "login_failed" in etl:
            summary["login_failed"] += c
        if "lockout" in etl:
            summary["account_lockouts"] += c
        if "unauthorized" in etl or "forbidden" in etl:
            summary["unauthorized_attempts"] += c
        if "password_changed" in etl or "force_logout" in etl or "session" in etl:
            summary["session_revocations"] += c
        if etl.startswith("super_admin_"):
            summary["admin_actions"] += c

    stmt = select(SecurityAuditLog)
    if date_from is not None:
        stmt = stmt.where(
            SecurityAuditLog.created_at >= datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc)
        )
    if date_to is not None:
        stmt = stmt.where(
            SecurityAuditLog.created_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        )
    if user_id is not None:
        stmt = stmt.where(SecurityAuditLog.user_id == user_id)
    if store_id is not None:
        stmt = stmt.where(SecurityAuditLog.store_id == store_id)
    if event_type and event_type.strip().upper() != "ALL":
        stmt = stmt.where(SecurityAuditLog.event_type == event_type.strip())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                SecurityAuditLog.event_type.ilike(q),
                SecurityAuditLog.detail_json.ilike(q),
                SecurityAuditLog.ip_address.ilike(q),
            )
        )

    sev_norm = (severity or "ALL").strip().upper()
    out_norm = (outcome or "ALL").strip().upper()

    # Fetch ordered rows (filter severity/outcome in Python only if requested, otherwise SQL paginate)
    if sev_norm == "ALL" and out_norm == "ALL":
        total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = list(
            db.scalars(
                stmt.order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
    else:
        all_rows = list(
            db.scalars(
                stmt.order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc()).limit(1000)
            ).all()
        )
        filtered = [
            r
            for r in all_rows
            if (sev_norm == "ALL" or classify_audit_event(r.event_type)[0] == sev_norm)
            and (out_norm == "ALL" or classify_audit_event(r.event_type)[1] == out_norm)
        ]
        total = len(filtered)
        rows = filtered[offset : offset + limit]

    user_ids = {r.user_id for r in rows if r.user_id is not None}
    store_ids = {r.store_id for r in rows if r.store_id is not None}
    users_by_id = (
        {u.id: u.username for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
        if user_ids
        else {}
    )
    stores_by_id = (
        {s.id: s.name for s in db.scalars(select(Store).where(Store.id.in_(store_ids))).all()}
        if store_ids
        else {}
    )

    items = []
    for r in rows:
        sev, out = classify_audit_event(r.event_type)
        items.append(
            ForensicsAuditItem(
                id=r.id,
                event_type=r.event_type,
                user_id=r.user_id,
                actor_username=users_by_id.get(r.user_id) if r.user_id else None,
                store_id=r.store_id,
                shop_name=stores_by_id.get(r.store_id) if r.store_id else None,
                ip_address=r.ip_address,
                detail_json=r.detail_json,
                created_at=r.created_at,
                severity=sev,
                outcome=out,
            )
        )

    active_lockouts = [
        LockedIdentifierItem(identifier=ident, retry_after_seconds=secs)
        for ident, secs in sorted(login_lockout.active_lockouts().items())
    ]

    return SecurityForensicsResponse(
        summary_counts=summary,
        active_lockouts=active_lockouts,
        items=items,
        total=total,
    )


def build_ai_intelligence(db: Session) -> PlatformAiIntelligenceResponse:
    rows = list(
        db.scalars(
            select(ExtractionFeedback).order_by(ExtractionFeedback.created_at.desc()).limit(1000)
        ).all()
    )
    total = len(rows)
    if total == 0:
        return PlatformAiIntelligenceResponse(
            invoices_tracked=0,
            overall_accuracy_pct=None,
            field_accuracy=[],
            supplier_accuracy=[],
        )

    sup_edits = sum(1 for r in rows if r.supplier_corrected)
    inv_no_edits = sum(1 for r in rows if r.invoice_number_corrected)
    date_edits = sum(1 for r in rows if r.invoice_date_corrected)
    tot_edits = sum(1 for r in rows if r.total_amount_corrected)
    total_lines = sum(int(r.total_lines or 0) for r in rows)
    line_edits = sum(int(r.corrected_lines_count or 0) for r in rows)

    def _acc(edits: int, denom: int) -> float:
        return round(((denom - edits) / max(1, denom)) * 100.0, 1)

    field_accuracy = [
        AiFieldAccuracyOut(
            field="supplier_name",
            corrected_count=sup_edits,
            total_invoices=total,
            accuracy_pct=_acc(sup_edits, total),
        ),
        AiFieldAccuracyOut(
            field="invoice_number",
            corrected_count=inv_no_edits,
            total_invoices=total,
            accuracy_pct=_acc(inv_no_edits, total),
        ),
        AiFieldAccuracyOut(
            field="invoice_date",
            corrected_count=date_edits,
            total_invoices=total,
            accuracy_pct=_acc(date_edits, total),
        ),
        AiFieldAccuracyOut(
            field="total_amount",
            corrected_count=tot_edits,
            total_invoices=total,
            accuracy_pct=_acc(tot_edits, total),
        ),
        AiFieldAccuracyOut(
            field="line_items",
            corrected_count=line_edits,
            total_invoices=total_lines,
            accuracy_pct=_acc(line_edits, total_lines) if total_lines > 0 else 100.0,
        ),
    ]

    overall = round(sum(float(r.accuracy_score_pct) for r in rows) / total, 1)

    by_sup: Dict[str, List[ExtractionFeedback]] = defaultdict(list)
    for r in rows:
        label = (r.supplier_name_normalized or "unknown").title()
        by_sup[label].append(r)

    supplier_accuracy: List[SupplierExtractionAccuracyOut] = []
    for label, group in by_sup.items():
        cnt = len(group)
        avg_acc = round(sum(float(x.accuracy_score_pct) for x in group) / cnt, 1)
        avg_lines = round(sum(int(x.total_lines or 0) for x in group) / cnt, 1)
        field_counts = {
            "supplier_name": sum(1 for x in group if x.supplier_corrected),
            "invoice_number": sum(1 for x in group if x.invoice_number_corrected),
            "invoice_date": sum(1 for x in group if x.invoice_date_corrected),
            "total_amount": sum(1 for x in group if x.total_amount_corrected),
            "line_items": sum(int(x.corrected_lines_count or 0) for x in group),
        }
        top_field = max(field_counts, key=lambda k: field_counts[k])
        most_corrected = top_field if field_counts[top_field] > 0 else None
        supplier_accuracy.append(
            SupplierExtractionAccuracyOut(
                supplier_label=label,
                invoices_tracked=cnt,
                avg_accuracy_pct=avg_acc,
                avg_lines_per_invoice=avg_lines,
                most_corrected_field=most_corrected,
            )
        )
    supplier_accuracy.sort(key=lambda x: (x.invoices_tracked, -x.avg_accuracy_pct), reverse=True)

    return PlatformAiIntelligenceResponse(
        invoices_tracked=total,
        overall_accuracy_pct=overall,
        field_accuracy=field_accuracy,
        supplier_accuracy=supplier_accuracy[:15],
    )


def build_onboarding_intelligence(db: Session) -> PlatformOnboardingResponse:
    stores = list(db.scalars(select(Store).order_by(Store.created_at.desc(), Store.id.desc())).all())
    if not stores:
        return PlatformOnboardingResponse(items=[])

    first_upload_map = {
        sid: dt
        for sid, dt in db.execute(
            select(Invoice.store_id, func.min(Invoice.created_at))
            .where(Invoice.store_id.is_not(None))
            .group_by(Invoice.store_id)
        ).all()
        if sid is not None
    }
    first_posted_map = {
        sid: dt
        for sid, dt in db.execute(
            select(Invoice.store_id, func.min(Invoice.updated_at))
            .where(
                Invoice.store_id.is_not(None),
                Invoice.status.in_([InvoiceStatus.POSTED, InvoiceStatus.APPROVED]),
            )
            .group_by(Invoice.store_id)
        ).all()
        if sid is not None
    }
    last_inv_map = {
        sid: (cnt, last_dt)
        for sid, cnt, last_dt in db.execute(
            select(Invoice.store_id, func.count(Invoice.id), func.max(Invoice.updated_at))
            .where(Invoice.store_id.is_not(None))
            .group_by(Invoice.store_id)
        ).all()
        if sid is not None
    }
    prod_map = {
        sid: int(cnt or 0)
        for sid, cnt in db.execute(
            select(Product.store_id, func.count(Product.id))
            .where(Product.store_id.is_not(None))
            .group_by(Product.store_id)
        ).all()
        if sid is not None
    }
    tg_owners = {
        u.store_id
        for u in db.scalars(
            select(User).where(
                User.store_id.is_not(None),
                User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]),
                User.telegram_chat_id.is_not(None),
                User.telegram_chat_id != "",
            )
        ).all()
        if u.store_id is not None
    }

    def _hours_diff(start_dt: Optional[datetime], end_dt: Optional[datetime]) -> Optional[float]:
        if start_dt is None or end_dt is None:
            return None
        s_utc = start_dt if start_dt.tzinfo else start_dt.replace(tzinfo=timezone.utc)
        e_utc = end_dt if end_dt.tzinfo else end_dt.replace(tzinfo=timezone.utc)
        return round(max(0.0, (e_utc - s_utc).total_seconds() / 3600.0), 1)

    items: List[ShopOnboardingHealthOut] = []
    for s in stores:
        up_dt = first_upload_map.get(s.id)
        post_dt = first_posted_map.get(s.id)
        inv_cnt, last_dt = last_inv_map.get(s.id, (0, None))
        prod_cnt = prod_map.get(s.id, 0)
        tg_ok = s.id in tg_owners

        score = 0
        breakdown: List[str] = []
        if s.is_active:
            score += 20
            breakdown.append("+20 active shop")
        if up_dt is not None:
            score += 20
            breakdown.append("+20 first invoice uploaded")
        if post_dt is not None:
            score += 25
            breakdown.append("+25 first invoice posted")
        if prod_cnt >= 5:
            score += 15
            breakdown.append("+15 >=5 SKUs catalogued")
        elif prod_cnt > 0:
            score += 8
            breakdown.append("+8 starter SKUs")
        if tg_ok:
            score += 20
            breakdown.append("+20 Telegram connected")

        items.append(
            ShopOnboardingHealthOut(
                store_id=s.id,
                shop_name=s.name,
                registered_at=s.created_at,
                hours_to_first_upload=_hours_diff(s.created_at, up_dt),
                hours_to_first_posted=_hours_diff(s.created_at, post_dt),
                telegram_connected=tg_ok,
                product_count=prod_cnt,
                invoice_count=int(inv_cnt or 0),
                last_activity_at=last_dt,
                health_score=min(100, score),
                score_breakdown=breakdown,
            )
        )
    return PlatformOnboardingResponse(items=items)
