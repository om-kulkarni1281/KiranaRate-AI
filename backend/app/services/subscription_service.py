"""SaaS subscription plan management, monthly usage tracking, and server-side quota enforcement."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, Store, StoreSubscription, SubscriptionPlan, User

DEFAULT_PLANS: List[Dict[str, Any]] = [
    {
        "code": "FREE",
        "name": "Free",
        "monthly_invoice_limit": 50,
        "max_staff_users": 2,
        "storage_limit_mb": 100,
        "advanced_features_enabled": False,
    },
    {
        "code": "STARTER",
        "name": "Starter",
        "monthly_invoice_limit": 250,
        "max_staff_users": 5,
        "storage_limit_mb": 500,
        "advanced_features_enabled": True,
    },
    {
        "code": "PRO",
        "name": "Pro",
        "monthly_invoice_limit": 1000,
        "max_staff_users": 15,
        "storage_limit_mb": 2048,
        "advanced_features_enabled": True,
    },
    {
        "code": "ENTERPRISE",
        "name": "Enterprise",
        "monthly_invoice_limit": None,
        "max_staff_users": None,
        "storage_limit_mb": 10240,
        "advanced_features_enabled": True,
    },
]


def _current_ym() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def ensure_default_plans(db: Session) -> None:
    existing = {p.code for p in db.scalars(select(SubscriptionPlan)).all()}
    added = False
    for spec in DEFAULT_PLANS:
        if spec["code"] not in existing:
            db.add(SubscriptionPlan(**spec, is_active=True))
            added = True
    if added:
        db.flush()


def get_or_create_store_subscription(db: Session, store_id: int) -> StoreSubscription:
    ensure_default_plans(db)
    sub = db.scalar(select(StoreSubscription).where(StoreSubscription.store_id == store_id))
    ym = _current_ym()
    if sub is None:
        # Backfill current month's existing invoice count without touching old records
        month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        used = int(
            db.scalar(
                select(func.count(Invoice.id)).where(
                    Invoice.store_id == store_id, Invoice.created_at >= month_start
                )
            )
            or 0
        )
        sub = StoreSubscription(
            store_id=store_id,
            plan_code="FREE",
            status="ACTIVE",
            period_start_ym=ym,
            invoices_used_in_period=used,
        )
        db.add(sub)
        db.flush()
    elif sub.period_start_ym != ym:
        # Safe monthly counter rollover (preserves all historical invoices)
        sub.period_start_ym = ym
        sub.invoices_used_in_period = 0
        db.flush()
    return sub


def _effective_limits(sub: StoreSubscription, plan: SubscriptionPlan) -> tuple[Optional[int], Optional[int], Optional[int]]:
    inv_limit = sub.custom_invoice_limit if sub.custom_invoice_limit is not None else plan.monthly_invoice_limit
    staff_limit = sub.custom_staff_limit if sub.custom_staff_limit is not None else plan.max_staff_users
    storage_limit = (
        sub.custom_storage_limit_mb if sub.custom_storage_limit_mb is not None else plan.storage_limit_mb
    )
    return inv_limit, staff_limit, storage_limit


def _pct(used: float, limit: Optional[float]) -> Optional[float]:
    if limit is None or limit <= 0:
        return None
    return round(min(100.0, (used / limit) * 100.0), 1)


def get_store_usage_summary(db: Session, store_id: int) -> Dict[str, Any]:
    sub = get_or_create_store_subscription(db, store_id)
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == sub.plan_code))
    if plan is None:
        ensure_default_plans(db)
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "FREE"))
    assert plan is not None

    inv_limit, staff_limit, storage_limit_mb = _effective_limits(sub, plan)
    staff_used = int(
        db.scalar(
            select(func.count(User.id)).where(
                User.store_id == store_id, User.role == "STAFF", User.is_active.is_(True)
            )
        )
        or 0
    )
    storage_bytes = int(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.file_size_bytes), 0)).where(Invoice.store_id == store_id)
        )
        or 0
    )
    storage_used_mb = round(storage_bytes / (1024 * 1024), 2)

    inv_pct = _pct(sub.invoices_used_in_period, inv_limit)
    staff_pct = _pct(staff_used, staff_limit)
    storage_pct = _pct(storage_used_mb, storage_limit_mb)

    warnings: List[str] = []
    if sub.status.upper() != "ACTIVE":
        warnings.append("Subscription is currently suspended. Contact platform support.")
    if inv_pct is not None and inv_pct >= 80.0:
        warnings.append(
            f"Monthly invoice quota at {inv_pct}% ({sub.invoices_used_in_period}/{inv_limit})."
        )
    if staff_pct is not None and staff_pct >= 80.0:
        warnings.append(f"Staff seat quota at {staff_pct}% ({staff_used}/{staff_limit}).")
    if storage_pct is not None and storage_pct >= 80.0:
        warnings.append(f"Storage quota at {storage_pct}% ({storage_used_mb}/{storage_limit_mb} MB).")

    return {
        "store_id": store_id,
        "plan_code": plan.code,
        "plan_name": plan.name,
        "status": sub.status,
        "period_start_ym": sub.period_start_ym,
        "invoices_used": sub.invoices_used_in_period,
        "monthly_invoice_limit": inv_limit,
        "invoice_usage_pct": inv_pct,
        "staff_used": staff_used,
        "max_staff_users": staff_limit,
        "staff_usage_pct": staff_pct,
        "storage_used_mb": storage_used_mb,
        "storage_limit_mb": storage_limit_mb,
        "storage_usage_pct": storage_pct,
        "advanced_features_enabled": bool(plan.advanced_features_enabled),
        "warning_80_pct": len(warnings) > 0,
        "warnings": warnings,
    }


def enforce_invoice_upload_quota(db: Session, store_id: Optional[int], incoming_bytes: int = 0) -> None:
    if store_id is None:
        return
    usage = get_store_usage_summary(db, store_id)
    if str(usage["status"]).upper() != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your shop subscription is suspended. Please contact platform administration.",
        )
    inv_limit = usage["monthly_invoice_limit"]
    if inv_limit is not None and int(usage["invoices_used"]) >= int(inv_limit):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Monthly invoice limit reached ({usage['invoices_used']}/{inv_limit} on {usage['plan_name']} plan). "
                "Upgrade your plan to scan more invoices this month."
            ),
        )
    storage_limit_mb = usage["storage_limit_mb"]
    if storage_limit_mb is not None:
        projected_mb = float(usage["storage_used_mb"]) + (incoming_bytes / (1024 * 1024))
        if projected_mb > float(storage_limit_mb):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Storage quota exceeded ({usage['storage_used_mb']}/{storage_limit_mb} MB on {usage['plan_name']} plan). "
                    "Upgrade your plan to upload additional invoices."
                ),
            )


def increment_invoice_usage(db: Session, store_id: Optional[int]) -> None:
    if store_id is None:
        return
    sub = get_or_create_store_subscription(db, store_id)
    sub.invoices_used_in_period = int(sub.invoices_used_in_period or 0) + 1
    db.flush()


def enforce_staff_quota(db: Session, store_id: Optional[int]) -> None:
    if store_id is None:
        return
    usage = get_store_usage_summary(db, store_id)
    if str(usage["status"]).upper() != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your shop subscription is suspended. Please contact platform administration.",
        )
    staff_limit = usage["max_staff_users"]
    if staff_limit is not None and int(usage["staff_used"]) >= int(staff_limit):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Staff account limit reached ({usage['staff_used']}/{staff_limit} on {usage['plan_name']} plan). "
                "Upgrade your plan to add more staff users."
            ),
        )
