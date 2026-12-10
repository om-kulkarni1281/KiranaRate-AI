"""Super Admin Portal API routes (strictly isolated, server-side SUPER_ADMIN RBAC)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, require_csrf, require_super_admin
from app.core.config import Settings
from app.core.metrics import runtime_metrics
from app.core.security import login_lockout
from app.models import (
    Invoice,
    InvoiceStatus,
    NotificationLog,
    NotificationStatus,
    Product,
    SecurityAuditLog,
    Store,
    SubscriptionPlan,
    Supplier,
    User,
)
from app.schemas.super_admin import (
    AccountSecurityActionResponse,
    AccountSecurityHistoryResponse,
    AccountStatusUpdateRequest,
    AuditLogListResponse,
    BackupIntelligenceResponse,
    FailedNotificationItem,
    FailedScanItem,
    ForensicsAuditItem,
    ObservabilityHistoryResponse,
    PlatformAccountListResponse,
    PlatformAccountOut,
    PlatformAiIntelligenceResponse,
    PlatformAnalyticsResponse,
    PlatformAuditItem,
    PlatformBusinessIntelligenceResponse,
    PlatformGovernanceConfigOut,
    PlatformGovernanceConfigUpdateRequest,
    PlatformMonitoringResponse,
    PlatformObservabilityResponse,
    PlatformOnboardingResponse,
    PlatformOverviewResponse,
    CentralTelegramManagementResponse,
    CentralTelegramShopItem,
    CentralTelegramTestResponse,
    AdminAlertTestResponse,
    ShopImpersonateResponse,
    ShopTelegramToggleRequest,
    RescanTriggerResponse,
    SecurityForensicsResponse,
    ShopDetailOut,
    ShopListResponse,
    ShopStatusUpdateRequest,
    ShopSubscriptionListResponse,
    ShopSubscriptionOut,
    ShopSubscriptionUpdateRequest,
    SubscriptionPaymentCreateRequest,
    SubscriptionPaymentOut,
    ShopSummaryOut,
    SubscriptionPlanOut,
)
from app.services.audit_log import record_audit_event
from app.services.backup_intel import get_backup_intelligence, run_manual_backup
from app.services.observability_persistence import query_observability_history
from app.services.platform_config import get_platform_config, update_platform_config
from app.services.scan_worker import scan_invoice_by_id
from app.services.subscription_service import (
    ensure_default_plans,
    get_or_create_store_subscription,
    get_store_usage_summary,
)
from app.services.super_admin_analytics import (
    build_ai_intelligence,
    build_business_intelligence,
    build_observability_report,
    build_onboarding_intelligence,
    build_platform_analytics,
    build_security_forensics,
    classify_audit_event,
)
from app.services.telegram_linking import mask_chat_id, unlink_telegram_account

router = APIRouter(
    prefix="/super-admin",
    tags=["super-admin"],
    dependencies=[Depends(require_super_admin)],
)


def _format_audit_items(
    db: Session,
    rows: list[SecurityAuditLog],
) -> list[PlatformAuditItem]:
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
    return [
        PlatformAuditItem(
            id=r.id,
            event_type=r.event_type,
            user_id=r.user_id,
            actor_username=users_by_id.get(r.user_id) if r.user_id else None,
            store_id=r.store_id,
            shop_name=stores_by_id.get(r.store_id) if r.store_id else None,
            ip_address=r.ip_address,
            detail_json=r.detail_json,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/overview", response_model=PlatformOverviewResponse)
def get_platform_overview(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> PlatformOverviewResponse:
    now = datetime.now(timezone.utc)
    cutoff_7d = now - timedelta(days=7)
    cutoff_30d = now - timedelta(days=30)

    total_shops = int(db.scalar(select(func.count(Store.id))) or 0)
    active_shops = int(db.scalar(select(func.count(Store.id)).where(Store.is_active.is_(True))) or 0)
    inactive_shops = max(0, total_shops - active_shops)

    total_shop_owners = int(
        db.scalar(
            select(func.count(User.id)).where(User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]))
        )
        or 0
    )
    total_staff = int(
        db.scalar(select(func.count(User.id)).where(User.role == "STAFF")) or 0
    )

    status_rows = db.execute(
        select(Invoice.status, func.count(Invoice.id)).group_by(Invoice.status)
    ).all()
    inv_counts: Dict[str, int] = {st.value: 0 for st in InvoiceStatus}
    total_invoices = 0
    for st, cnt in status_rows:
        key = st.value if hasattr(st, "value") else str(st)
        inv_counts[key] = int(cnt or 0)
        total_invoices += int(cnt or 0)

    total_products = int(db.scalar(select(func.count(Product.id))) or 0)
    total_suppliers = int(db.scalar(select(func.count(Supplier.id))) or 0)
    new_7d = int(
        db.scalar(select(func.count(Store.id)).where(Store.created_at >= cutoff_7d)) or 0
    )
    new_30d = int(
        db.scalar(select(func.count(Store.id)).where(Store.created_at >= cutoff_30d)) or 0
    )

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    snap = runtime_metrics.snapshot()
    recent_logs = list(
        db.scalars(
            select(SecurityAuditLog).order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc()).limit(12)
        ).all()
    )

    return PlatformOverviewResponse(
        total_shops=total_shops,
        active_shops=active_shops,
        inactive_shops=inactive_shops,
        total_shop_owners=total_shop_owners,
        total_staff=total_staff,
        total_invoices=total_invoices,
        invoice_status_counts=inv_counts,
        total_products=total_products,
        total_suppliers=total_suppliers,
        new_registrations_7d=new_7d,
        new_registrations_30d=new_30d,
        system_health={
            "database_connected": db_ok,
            "ai_provider": cfg.ai_provider,
            "notification_provider": cfg.notification_provider,
            "telegram_polling_enabled": cfg.telegram_polling_enabled,
            "last_sweep_at": snap["worker"]["last_sweep_at"],
            "last_sweep_error": snap["worker"]["last_sweep_error"],
        },
        recent_activity=_format_audit_items(db, recent_logs),
    )


@router.get("/shops", response_model=ShopListResponse)
def list_shops(
    search: Optional[str] = Query(default=None, max_length=120),
    status_filter: str = Query(default="ALL", alias="status"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ShopListResponse:
    stmt = select(Store)
    st_norm = (status_filter or "ALL").strip().upper()
    if st_norm == "ACTIVE":
        stmt = stmt.where(Store.is_active.is_(True))
    elif st_norm == "INACTIVE":
        stmt = stmt.where(Store.is_active.is_(False))

    if search and search.strip():
        q = f"%{search.strip()}%"
        matching_store_ids = select(User.store_id).where(
            User.store_id.is_not(None),
            or_(User.username.ilike(q), User.email.ilike(q), User.owner_name.ilike(q)),
        )
        stmt = stmt.where(
            or_(
                Store.name.ilike(q),
                Store.owner_name.ilike(q),
                Store.id.in_(matching_store_ids),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    shops = list(
        db.scalars(stmt.order_by(Store.created_at.desc(), Store.id.desc()).limit(limit).offset(offset)).all()
    )
    if not shops:
        return ShopListResponse(items=[], total=total)

    shop_ids = [s.id for s in shops]

    # Grouped queries to avoid N+1
    inv_rows = db.execute(
        select(Invoice.store_id, Invoice.status, func.count(Invoice.id))
        .where(Invoice.store_id.in_(shop_ids))
        .group_by(Invoice.store_id, Invoice.status)
    ).all()
    inv_total_map: Dict[int, int] = {}
    inv_posted_map: Dict[int, int] = {}
    for sid, st, cnt in inv_rows:
        if sid is None:
            continue
        inv_total_map[sid] = inv_total_map.get(sid, 0) + int(cnt or 0)
        if st in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED):
            inv_posted_map[sid] = inv_posted_map.get(sid, 0) + int(cnt or 0)

    prod_map = {
        sid: int(cnt or 0)
        for sid, cnt in db.execute(
            select(Product.store_id, func.count(Product.id))
            .where(Product.store_id.in_(shop_ids))
            .group_by(Product.store_id)
        ).all()
        if sid is not None
    }
    sup_map = {
        sid: int(cnt or 0)
        for sid, cnt in db.execute(
            select(Supplier.store_id, func.count(Supplier.id))
            .where(Supplier.store_id.in_(shop_ids))
            .group_by(Supplier.store_id)
        ).all()
        if sid is not None
    }

    owners = list(
        db.scalars(
            select(User)
            .where(User.store_id.in_(shop_ids), User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]))
            .order_by(User.id.asc())
        ).all()
    )
    owner_by_store: Dict[int, User] = {}
    for u in owners:
        if u.store_id is not None and u.store_id not in owner_by_store:
            owner_by_store[u.store_id] = u

    items = []
    for s in shops:
        owner = owner_by_store.get(s.id)
        items.append(
            ShopSummaryOut(
                id=s.id,
                name=s.name,
                owner_name=s.owner_name,
                owner_username=owner.username if owner else None,
                owner_email=owner.email if owner else None,
                is_active=s.is_active,
                invoice_count=inv_total_map.get(s.id, 0),
                posted_invoice_count=inv_posted_map.get(s.id, 0),
                product_count=prod_map.get(s.id, 0),
                supplier_count=sup_map.get(s.id, 0),
                telegram_connected=bool(owner and (owner.telegram_chat_id or "").strip()),
                created_at=s.created_at,
            )
        )
    return ShopListResponse(items=items, total=total)


@router.get("/shops/{shop_id}", response_model=ShopDetailOut)
def get_shop_detail(
    shop_id: int,
    db: Session = Depends(get_db),
) -> ShopDetailOut:
    shop = db.scalar(select(Store).where(Store.id == shop_id))
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    owner = db.scalar(
        select(User)
        .where(User.store_id == shop_id, User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]))
        .order_by(User.id.asc())
    )
    staff_count = int(
        db.scalar(select(func.count(User.id)).where(User.store_id == shop_id, User.role == "STAFF")) or 0
    )

    inv_rows = db.execute(
        select(Invoice.status, func.count(Invoice.id))
        .where(Invoice.store_id == shop_id)
        .group_by(Invoice.status)
    ).all()
    inv_counts: Dict[str, int] = {st.value: 0 for st in InvoiceStatus}
    total_inv = 0
    posted_inv = 0
    for st, cnt in inv_rows:
        key = st.value if hasattr(st, "value") else str(st)
        c = int(cnt or 0)
        inv_counts[key] = c
        total_inv += c
        if st in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED):
            posted_inv += c

    product_count = int(db.scalar(select(func.count(Product.id)).where(Product.store_id == shop_id)) or 0)
    supplier_count = int(db.scalar(select(func.count(Supplier.id)).where(Supplier.store_id == shop_id)) or 0)

    recent_logs = list(
        db.scalars(
            select(SecurityAuditLog)
            .where(SecurityAuditLog.store_id == shop_id)
            .order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc())
            .limit(20)
        ).all()
    )

    ai_total_tokens = int(
        db.scalar(
            select(
                func.coalesce(
                    func.sum(func.coalesce(Invoice.ai_input_tokens, 0) + func.coalesce(Invoice.ai_output_tokens, 0)),
                    0,
                )
            ).where(Invoice.store_id == shop_id)
        )
        or 0
    )

    return ShopDetailOut(
        id=shop.id,
        name=shop.name,
        owner_name=shop.owner_name,
        owner_username=owner.username if owner else None,
        owner_email=owner.email if owner else None,
        is_active=shop.is_active,
        invoice_count=total_inv,
        posted_invoice_count=posted_inv,
        product_count=product_count,
        supplier_count=supplier_count,
        telegram_connected=bool(owner and (owner.telegram_chat_id or "").strip()),
        telegram_chat_masked=mask_chat_id(owner.telegram_chat_id) if owner else None,
        staff_count=staff_count,
        invoice_status_counts=inv_counts,
        ai_total_tokens=ai_total_tokens,
        recent_events=_format_audit_items(db, recent_logs),
        created_at=shop.created_at,
    )


@router.patch(
    "/shops/{shop_id}/status",
    response_model=ShopSummaryOut,
    dependencies=[Depends(require_csrf)],
)
def update_shop_status(
    shop_id: int,
    payload: ShopStatusUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> ShopSummaryOut:
    shop = db.scalar(select(Store).where(Store.id == shop_id))
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    shop.is_active = bool(payload.is_active)
    if not shop.is_active:
        db.execute(
            update(User)
            .where(User.store_id == shop_id)
            .values(session_version=User.session_version + 1)
        )

    record_audit_event(
        db,
        event_type="super_admin_shop_status_updated",
        user_id=admin_user.id,
        store_id=shop.id,
        request=request,
        details={"shop_id": shop.id, "shop_name": shop.name, "is_active": shop.is_active},
    )
    db.commit()
    db.refresh(shop)

    owner = db.scalar(
        select(User)
        .where(User.store_id == shop_id, User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]))
        .order_by(User.id.asc())
    )
    inv_count = int(db.scalar(select(func.count(Invoice.id)).where(Invoice.store_id == shop_id)) or 0)
    posted_count = int(
        db.scalar(
            select(func.count(Invoice.id)).where(
                Invoice.store_id == shop_id,
                Invoice.status.in_([InvoiceStatus.POSTED, InvoiceStatus.APPROVED]),
            )
        )
        or 0
    )
    prod_count = int(db.scalar(select(func.count(Product.id)).where(Product.store_id == shop_id)) or 0)
    sup_count = int(db.scalar(select(func.count(Supplier.id)).where(Supplier.store_id == shop_id)) or 0)

    return ShopSummaryOut(
        id=shop.id,
        name=shop.name,
        owner_name=shop.owner_name,
        owner_username=owner.username if owner else None,
        owner_email=owner.email if owner else None,
        is_active=shop.is_active,
        invoice_count=inv_count,
        posted_invoice_count=posted_count,
        product_count=prod_count,
        supplier_count=sup_count,
        telegram_connected=bool(owner and (owner.telegram_chat_id or "").strip()),
        created_at=shop.created_at,
    )


@router.get("/accounts", response_model=PlatformAccountListResponse)
def list_platform_accounts(
    search: Optional[str] = Query(default=None, max_length=120),
    role: str = Query(default="ALL"),
    status_filter: str = Query(default="ALL", alias="status"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PlatformAccountListResponse:
    stmt = select(User)
    role_norm = (role or "ALL").strip().upper()
    if role_norm != "ALL":
        stmt = stmt.where(func.upper(User.role) == role_norm)

    st_norm = (status_filter or "ALL").strip().upper()
    if st_norm == "ACTIVE":
        stmt = stmt.where(User.is_active.is_(True))
    elif st_norm == "SUSPENDED":
        stmt = stmt.where(User.is_active.is_(False))

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(User.username.ilike(q), User.email.ilike(q), User.owner_name.ilike(q))
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    users = list(
        db.scalars(stmt.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)).all()
    )
    store_ids = {u.store_id for u in users if u.store_id is not None}
    stores_by_id = (
        {s.id: s.name for s in db.scalars(select(Store).where(Store.id.in_(store_ids))).all()}
        if store_ids
        else {}
    )

    items = [
        PlatformAccountOut(
            id=u.id,
            username=u.username,
            email=u.email,
            owner_name=u.owner_name,
            role=u.role,
            is_active=u.is_active,
            store_id=u.store_id,
            shop_name=stores_by_id.get(u.store_id) if u.store_id else None,
            telegram_connected=bool((u.telegram_chat_id or "").strip()),
            created_at=u.created_at,
        )
        for u in users
    ]
    return PlatformAccountListResponse(items=items, total=total)


@router.patch(
    "/accounts/{user_id}/status",
    response_model=PlatformAccountOut,
    dependencies=[Depends(require_csrf)],
)
def update_account_status(
    user_id: int,
    payload: AccountStatusUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> PlatformAccountOut:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if target.id == admin_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot suspend your own active Super Admin session.",
        )

    target.is_active = bool(payload.is_active)
    if not target.is_active:
        target.session_version = int(target.session_version or 1) + 1
    db.add(target)

    record_audit_event(
        db,
        event_type="super_admin_account_status_updated",
        user_id=admin_user.id,
        store_id=target.store_id,
        request=request,
        details={
            "target_user_id": target.id,
            "target_username": target.username,
            "is_active": target.is_active,
        },
    )
    db.commit()
    db.refresh(target)

    shop_name = (
        db.scalar(select(Store.name).where(Store.id == target.store_id))
        if target.store_id is not None
        else None
    )
    return PlatformAccountOut(
        id=target.id,
        username=target.username,
        email=target.email,
        owner_name=target.owner_name,
        role=target.role,
        is_active=target.is_active,
        store_id=target.store_id,
        shop_name=shop_name,
        telegram_connected=bool((target.telegram_chat_id or "").strip()),
        created_at=target.created_at,
    )


@router.get("/monitoring", response_model=PlatformMonitoringResponse)
def get_platform_monitoring(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> PlatformMonitoringResponse:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    snap = runtime_metrics.snapshot()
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

    return PlatformMonitoringResponse(
        backend_status="ok" if db_ok else "degraded",
        database_connected=db_ok,
        ai_provider=cfg.ai_provider,
        gemini_configured=bool((cfg.gemini_api_key or "").strip()),
        gemini_model=cfg.gemini_model,
        notification_provider=cfg.notification_provider,
        telegram_configured=bool((cfg.telegram_bot_token or "").strip()),
        telegram_polling_enabled=bool(cfg.telegram_polling_enabled),
        sweep_enabled=bool(cfg.notification_sweep_enabled),
        last_sweep_at=snap["worker"]["last_sweep_at"],
        last_sweep_error=snap["worker"]["last_sweep_error"],
        api_requests_total=int(snap["api"]["total_requests"]),
        api_errors_total=int(snap["api"]["error_5xx_count"]),
        ai_calls_total=int(snap["ai"]["calls_total"]),
        ai_failures_total=int(snap["ai"]["calls_failed"]),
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
    )


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_platform_audit_logs(
    event_type: str = Query(default="ALL", max_length=64),
    search: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AuditLogListResponse:
    stmt = select(SecurityAuditLog)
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

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return AuditLogListResponse(items=_format_audit_items(db, rows), total=total)


# --- Module 1: Advanced Analytics ---


@router.get("/analytics", response_model=PlatformAnalyticsResponse)
def get_platform_analytics(
    range_key: str = Query(default="30d", alias="range"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
) -> PlatformAnalyticsResponse:
    return build_platform_analytics(
        db,
        range_key=range_key,
        start_date=start_date,
        end_date=end_date,
    )


# --- Module 2: Business Intelligence & Operations ---


@router.get("/business-intelligence", response_model=PlatformBusinessIntelligenceResponse)
def get_platform_business_intelligence(
    db: Session = Depends(get_db),
) -> PlatformBusinessIntelligenceResponse:
    return build_business_intelligence(db)


# --- Module 3: Advanced Observability ---


@router.get("/observability", response_model=PlatformObservabilityResponse)
def get_platform_observability(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> PlatformObservabilityResponse:
    return build_observability_report(db, cfg)


# --- Module 4: Security Forensics & Account Security Controls ---


@router.get("/security-forensics", response_model=SecurityForensicsResponse)
def get_security_forensics(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    user_id: Optional[int] = Query(default=None, ge=1),
    store_id: Optional[int] = Query(default=None, ge=1),
    event_type: str = Query(default="ALL", max_length=64),
    severity: str = Query(default="ALL", max_length=16),
    outcome: str = Query(default="ALL", max_length=16),
    search: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> SecurityForensicsResponse:
    return build_security_forensics(
        db,
        date_from=date_from,
        date_to=date_to,
        user_id=user_id,
        store_id=store_id,
        event_type=event_type,
        severity=severity,
        outcome=outcome,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/accounts/{user_id}/unlock",
    response_model=AccountSecurityActionResponse,
    dependencies=[Depends(require_csrf)],
)
def unlock_account_lockout(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> AccountSecurityActionResponse:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    cleared_user = login_lockout.unlock(target.username.lower())
    cleared_email = login_lockout.unlock(target.email.lower())
    cleared = bool(cleared_user or cleared_email)

    record_audit_event(
        db,
        event_type="super_admin_account_unlocked",
        user_id=admin_user.id,
        store_id=target.store_id,
        request=request,
        details={
            "target_user_id": target.id,
            "target_username": target.username,
            "lockout_cleared": cleared,
        },
    )
    db.commit()

    return AccountSecurityActionResponse(
        user_id=target.id,
        username=target.username,
        is_active=target.is_active,
        session_version=int(target.session_version or 1),
        lockout_cleared=cleared,
        message=(
            "Account login lockout cleared."
            if cleared
            else "No active lockout found; security check recorded."
        ),
    )


@router.post(
    "/accounts/{user_id}/force-logout",
    response_model=AccountSecurityActionResponse,
    dependencies=[Depends(require_csrf)],
)
def force_logout_account(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> AccountSecurityActionResponse:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if target.id == admin_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot force-logout your own active Super Admin session.",
        )

    target.session_version = int(target.session_version or 1) + 1
    db.add(target)

    record_audit_event(
        db,
        event_type="super_admin_force_logout",
        user_id=admin_user.id,
        store_id=target.store_id,
        request=request,
        details={
            "target_user_id": target.id,
            "target_username": target.username,
            "new_session_version": target.session_version,
        },
    )
    db.commit()
    db.refresh(target)

    return AccountSecurityActionResponse(
        user_id=target.id,
        username=target.username,
        is_active=target.is_active,
        session_version=int(target.session_version),
        lockout_cleared=False,
        message="All active sessions for this account have been revoked.",
    )


@router.get("/accounts/{user_id}/security-history", response_model=AccountSecurityHistoryResponse)
def get_account_security_history(
    user_id: int,
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AccountSecurityHistoryResponse:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    shop_name = (
        db.scalar(select(Store.name).where(Store.id == target.store_id))
        if target.store_id is not None
        else None
    )
    account_out = PlatformAccountOut(
        id=target.id,
        username=target.username,
        email=target.email,
        owner_name=target.owner_name,
        role=target.role,
        is_active=target.is_active,
        store_id=target.store_id,
        shop_name=shop_name,
        telegram_connected=bool((target.telegram_chat_id or "").strip()),
        created_at=target.created_at,
    )

    locked_u, retry_u = login_lockout.is_locked(target.username.lower())
    locked_e, retry_e = login_lockout.is_locked(target.email.lower())
    is_locked = bool(locked_u or locked_e)
    retry_secs = max(retry_u if locked_u else 0, retry_e if locked_e else 0)

    logs = list(
        db.scalars(
            select(SecurityAuditLog)
            .where(
                or_(
                    SecurityAuditLog.user_id == target.id,
                    SecurityAuditLog.detail_json.ilike(f'%"target_user_id": {target.id}%'),
                )
            )
            .order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc())
            .limit(limit)
        ).all()
    )
    formatted = _format_audit_items(db, logs)
    events = [
        ForensicsAuditItem(
            **item.model_dump(),
            severity=classify_audit_event(item.event_type)[0],
            outcome=classify_audit_event(item.event_type)[1],
        )
        for item in formatted
    ]
    return AccountSecurityHistoryResponse(
        account=account_out,
        is_locked=is_locked,
        lockout_retry_after_seconds=retry_secs,
        events=events,
    )


# --- Module 5: Platform Governance & Settings ---


def _subscription_readiness_metadata() -> Dict[str, object]:
    return {
        "billing_integrated": False,
        "status": "ARCHITECTURE_READY",
        "supported_future_plans": [
            {"code": "FREE_STARTER", "label": "Starter", "monthly_invoice_cap": 50},
            {"code": "GROWTH_PRO", "label": "Growth", "monthly_invoice_cap": 500},
            {"code": "ENTERPRISE_MULTI", "label": "Enterprise", "monthly_invoice_cap": None},
        ],
        "note": "Payment gateway and billing history are intentionally deferred; Store.is_active and per-shop usage telemetry provide tenant gating readiness.",
    }


@router.get("/governance/config", response_model=PlatformGovernanceConfigOut)
def get_governance_config(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> PlatformGovernanceConfigOut:
    data = get_platform_config(db, cfg)
    return PlatformGovernanceConfigOut(
        **data,
        subscription_readiness=_subscription_readiness_metadata(),
    )


@router.patch(
    "/governance/config",
    response_model=PlatformGovernanceConfigOut,
    dependencies=[Depends(require_csrf)],
)
def patch_governance_config(
    payload: PlatformGovernanceConfigUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    admin_user: User = Depends(require_super_admin),
) -> PlatformGovernanceConfigOut:
    updates = payload.model_dump(exclude_none=True)
    updated = update_platform_config(
        db,
        cfg,
        updates=updates,
        updated_by=admin_user.id,
    )
    record_audit_event(
        db,
        event_type="super_admin_governance_config_updated",
        user_id=admin_user.id,
        store_id=admin_user.store_id,
        request=request,
        details={"updated_keys": sorted(updates.keys())},
    )
    db.commit()
    return PlatformGovernanceConfigOut(
        **updated,
        subscription_readiness=_subscription_readiness_metadata(),
    )


# --- P1: AI Extraction Intelligence & One-Click Failed Scan Rescan ---


@router.get("/ai-intelligence", response_model=PlatformAiIntelligenceResponse)
def get_ai_intelligence(
    db: Session = Depends(get_db),
) -> PlatformAiIntelligenceResponse:
    return build_ai_intelligence(db)


@router.post(
    "/scans/rescan-failed",
    response_model=RescanTriggerResponse,
    dependencies=[Depends(require_csrf)],
)
def rescan_all_failed_scans(
    request: Request,
    background_tasks: BackgroundTasks,
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> RescanTriggerResponse:
    failed_list = list(
        db.scalars(
            select(Invoice)
            .where(Invoice.status == InvoiceStatus.SCAN_FAILED)
            .order_by(Invoice.updated_at.desc(), Invoice.id.desc())
            .limit(limit)
        ).all()
    )
    ids = [inv.id for inv in failed_list]
    for inv in failed_list:
        inv.status = InvoiceStatus.QUEUED
        inv.error_message = None

    record_audit_event(
        db,
        event_type="super_admin_bulk_rescan",
        user_id=admin_user.id,
        store_id=admin_user.store_id,
        request=request,
        details={"invoice_ids": ids, "count": len(ids)},
    )
    db.commit()

    session_factory = request.app.state.session_factory
    storage_dir = request.app.state.settings.storage_path
    extractor = request.app.state.extractor
    for inv_id in ids:
        background_tasks.add_task(
            scan_invoice_by_id,
            session_factory=session_factory,
            storage_dir=storage_dir,
            extractor=extractor,
            invoice_id=inv_id,
        )

    return RescanTriggerResponse(
        rescanned_ids=ids,
        queued_count=len(ids),
        message=(
            f"Queued {len(ids)} failed invoice(s) for background rescan."
            if ids
            else "No failed invoices to rescan."
        ),
    )


@router.post(
    "/scans/{invoice_id}/rescan",
    response_model=RescanTriggerResponse,
    dependencies=[Depends(require_csrf)],
)
def rescan_single_failed_scan(
    invoice_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> RescanTriggerResponse:
    inv = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    if inv.status != InvoiceStatus.SCAN_FAILED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invoice #{invoice_id} is in status {inv.status.value} (expected SCAN_FAILED).",
        )

    inv.status = InvoiceStatus.QUEUED
    inv.error_message = None
    record_audit_event(
        db,
        event_type="super_admin_scan_rescan",
        user_id=admin_user.id,
        store_id=inv.store_id,
        request=request,
        details={"invoice_id": inv.id, "invoice_uid": inv.invoice_uid},
    )
    db.commit()

    background_tasks.add_task(
        scan_invoice_by_id,
        session_factory=request.app.state.session_factory,
        storage_dir=request.app.state.settings.storage_path,
        extractor=request.app.state.extractor,
        invoice_id=inv.id,
    )

    return RescanTriggerResponse(
        rescanned_ids=[inv.id],
        queued_count=1,
        message=f"Invoice #{inv.id} queued for background rescan.",
    )


# --- P2: Persistent Observability History & Backup Intelligence ---


@router.get("/observability/history", response_model=ObservabilityHistoryResponse)
def get_observability_history(
    range_key: str = Query(default="24h", alias="range"),
    db: Session = Depends(get_db),
) -> ObservabilityHistoryResponse:
    data = query_observability_history(db, range_key=range_key)
    return ObservabilityHistoryResponse(**data)


@router.get("/backups/status", response_model=BackupIntelligenceResponse)
def get_backups_status(
    cfg: Settings = Depends(get_app_settings),
) -> BackupIntelligenceResponse:
    return BackupIntelligenceResponse(**get_backup_intelligence(cfg))


@router.post(
    "/backups/run",
    response_model=BackupIntelligenceResponse,
    dependencies=[Depends(require_csrf)],
)
def trigger_manual_backup(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    admin_user: User = Depends(require_super_admin),
) -> BackupIntelligenceResponse:
    try:
        result = run_manual_backup(cfg)
    except Exception as exc:
        from app.services.platform_config import send_platform_admin_alert

        send_platform_admin_alert(
            db,
            cfg,
            title="Manual Backup Failed",
            message=f"Backup run triggered by {admin_user.username} failed: {type(exc).__name__}",
        )
        record_audit_event(
            db,
            event_type="super_admin_manual_backup_failed",
            user_id=admin_user.id,
            store_id=admin_user.store_id,
            request=request,
            details={"error": str(exc)[:200]},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Backup failed: {exc}",
        ) from exc

    record_audit_event(
        db,
        event_type="super_admin_manual_backup",
        user_id=admin_user.id,
        store_id=admin_user.store_id,
        request=request,
        details={
            "latest_backup_name": result.get("latest_backup_name"),
            "integrity_status": result.get("integrity_status"),
            "offsite_status": result.get("offsite_status"),
        },
    )
    db.commit()
    return BackupIntelligenceResponse(**result)


# --- P3: SaaS Subscriptions, Quotas & Onboarding Intelligence ---


@router.get("/subscriptions", response_model=ShopSubscriptionListResponse)
def list_shop_subscriptions(
    db: Session = Depends(get_db),
) -> ShopSubscriptionListResponse:
    ensure_default_plans(db)
    plans = [
        SubscriptionPlanOut(
            code=p.code,
            name=p.name,
            monthly_invoice_limit=p.monthly_invoice_limit,
            max_staff_users=p.max_staff_users,
            storage_limit_mb=p.storage_limit_mb,
            advanced_features_enabled=p.advanced_features_enabled,
        )
        for p in db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.code.asc())).all()
    ]
    stores = list(db.scalars(select(Store).order_by(Store.id.desc())).all())
    items: list[ShopSubscriptionOut] = []
    for s in stores:
        usage = get_store_usage_summary(db, s.id)
        items.append(
            ShopSubscriptionOut(
                store_id=s.id,
                shop_name=s.name,
                is_shop_active=s.is_active,
                plan_code=str(usage["plan_code"]),
                plan_name=str(usage["plan_name"]),
                status=str(usage["status"]),
                period_start_ym=str(usage["period_start_ym"]),
                invoices_used=int(usage["invoices_used"]),
                monthly_invoice_limit=usage["monthly_invoice_limit"],
                invoice_usage_pct=usage["invoice_usage_pct"],
                staff_used=int(usage["staff_used"]),
                max_staff_users=usage["max_staff_users"],
                storage_used_mb=float(usage["storage_used_mb"]),
                storage_limit_mb=usage["storage_limit_mb"],
                warning_80_pct=bool(usage["warning_80_pct"]),
            )
        )
    db.commit()
    return ShopSubscriptionListResponse(plans=plans, items=items)


@router.patch(
    "/subscriptions/{store_id}",
    response_model=ShopSubscriptionOut,
    dependencies=[Depends(require_csrf)],
)
def update_shop_subscription(
    store_id: int,
    payload: ShopSubscriptionUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> ShopSubscriptionOut:
    shop = db.scalar(select(Store).where(Store.id == store_id))
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    sub = get_or_create_store_subscription(db, store_id)
    if payload.plan_code is not None:
        code = payload.plan_code.strip().upper()
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown subscription plan '{code}'.",
            )
        sub.plan_code = plan.code
    if payload.status is not None:
        st_norm = payload.status.strip().upper()
        if st_norm not in ("ACTIVE", "SUSPENDED"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Subscription status must be ACTIVE or SUSPENDED.",
            )
        sub.status = st_norm
    if payload.custom_invoice_limit is not None:
        sub.custom_invoice_limit = payload.custom_invoice_limit
    if payload.custom_staff_limit is not None:
        sub.custom_staff_limit = payload.custom_staff_limit
    if payload.custom_storage_limit_mb is not None:
        sub.custom_storage_limit_mb = payload.custom_storage_limit_mb
    sub.updated_by = admin_user.id
    db.add(sub)

    record_audit_event(
        db,
        event_type="super_admin_subscription_updated",
        user_id=admin_user.id,
        store_id=store_id,
        request=request,
        details={
            "plan_code": sub.plan_code,
            "status": sub.status,
            "custom_invoice_limit": sub.custom_invoice_limit,
            "custom_staff_limit": sub.custom_staff_limit,
        },
    )
    db.commit()
    usage = get_store_usage_summary(db, store_id)
    return ShopSubscriptionOut(
        store_id=shop.id,
        shop_name=shop.name,
        is_shop_active=shop.is_active,
        plan_code=str(usage["plan_code"]),
        plan_name=str(usage["plan_name"]),
        status=str(usage["status"]),
        period_start_ym=str(usage["period_start_ym"]),
        invoices_used=int(usage["invoices_used"]),
        monthly_invoice_limit=usage["monthly_invoice_limit"],
        invoice_usage_pct=usage["invoice_usage_pct"],
        staff_used=int(usage["staff_used"]),
        max_staff_users=usage["max_staff_users"],
        storage_used_mb=float(usage["storage_used_mb"]),
        storage_limit_mb=usage["storage_limit_mb"],
        warning_80_pct=bool(usage["warning_80_pct"]),
    )


@router.get("/onboarding", response_model=PlatformOnboardingResponse)
def get_platform_onboarding(
    db: Session = Depends(get_db),
) -> PlatformOnboardingResponse:
    return build_onboarding_intelligence(db)


@router.get("/telegram", response_model=CentralTelegramManagementResponse)
def get_central_telegram_status(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> CentralTelegramManagementResponse:
    from app.core.metrics import runtime_metrics
    from app.models import NotificationLog, NotificationStatus

    snap = runtime_metrics.snapshot()
    tg_snap = snap["telegram"]
    worker_snap = snap["worker"]

    stores = list(db.scalars(select(Store).order_by(Store.id.asc())).all())
    owners_by_store: dict[int, User] = {}
    for u in db.scalars(
        select(User)
        .where(User.store_id.is_not(None), User.role.in_(["STORE_OWNER", "ADMIN"]))
        .order_by(User.id.asc())
    ).all():
        if u.store_id is not None and u.store_id not in owners_by_store:
            owners_by_store[u.store_id] = u

    items: List[CentralTelegramShopItem] = []
    linked_count = 0
    disabled_count = 0
    for st in stores:
        owner = owners_by_store.get(st.id)
        connected = bool(owner and (owner.telegram_chat_id or "").strip())
        enabled = bool(getattr(st, "telegram_enabled", True))
        if connected:
            linked_count += 1
        if not enabled:
            disabled_count += 1
        items.append(
            CentralTelegramShopItem(
                store_id=st.id,
                shop_name=st.name,
                owner_username=owner.username if owner else None,
                telegram_enabled=enabled,
                telegram_connected=connected,
                telegram_username=owner.telegram_username if owner else None,
                telegram_chat_masked=mask_chat_id(owner.telegram_chat_id) if owner and connected else None,
                telegram_linked_at=owner.telegram_linked_at if owner else None,
            )
        )

    last_sent_at = db.scalar(
        select(func.max(NotificationLog.sent_at)).where(
            NotificationLog.channel == "telegram",
            NotificationLog.status == NotificationStatus.SENT,
        )
    )
    tg_invoices = int(
        db.scalar(select(func.count(Invoice.id)).where(Invoice.source == "TELEGRAM")) or 0
    )

    return CentralTelegramManagementResponse(
        bot_configured=bool((cfg.telegram_bot_token or "").strip()),
        bot_username=(cfg.telegram_bot_username or "").strip() or None,
        polling_enabled=bool(cfg.telegram_polling_enabled),
        webhook_secret_configured=bool((cfg.telegram_webhook_secret or "").strip()),
        polls_total=int(tg_snap["polls_total"]),
        poll_failures=int(tg_snap["poll_failures"]),
        last_poll_at=tg_snap["last_poll_at"],
        last_poll_error=tg_snap["last_poll_error"],
        last_message_sent_at=last_sent_at,
        worker_last_run_at=worker_snap.get("last_sweep_at"),
        total_linked_shops=linked_count,
        disabled_shops_count=disabled_count,
        telegram_invoices_total=tg_invoices,
        shops=items,
    )


@router.patch(
    "/telegram/shops/{store_id}",
    response_model=CentralTelegramShopItem,
    dependencies=[Depends(require_csrf)],
)
def toggle_shop_telegram_integration(
    store_id: int,
    payload: ShopTelegramToggleRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> CentralTelegramShopItem:
    store = db.scalar(select(Store).where(Store.id == store_id))
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    store.telegram_enabled = bool(payload.telegram_enabled)
    db.add(store)
    record_audit_event(
        db,
        event_type="super_admin_telegram_toggled",
        user_id=admin_user.id,
        store_id=store.id,
        request=request,
        details={"telegram_enabled": store.telegram_enabled},
    )
    db.commit()
    db.refresh(store)

    owner = db.scalar(
        select(User)
        .where(User.store_id == store.id, User.role.in_(["STORE_OWNER", "ADMIN"]))
        .order_by(User.id.asc())
    )
    connected = bool(owner and (owner.telegram_chat_id or "").strip())
    return CentralTelegramShopItem(
        store_id=store.id,
        shop_name=store.name,
        owner_username=owner.username if owner else None,
        telegram_enabled=store.telegram_enabled,
        telegram_connected=connected,
        telegram_username=owner.telegram_username if owner else None,
        telegram_chat_masked=mask_chat_id(owner.telegram_chat_id) if owner and connected else None,
        telegram_linked_at=owner.telegram_linked_at if owner else None,
    )


@router.post(
    "/telegram/shops/{store_id}/disconnect",
    response_model=CentralTelegramShopItem,
    dependencies=[Depends(require_csrf)],
)
def disconnect_shop_telegram_integration(
    store_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> CentralTelegramShopItem:
    store = db.scalar(select(Store).where(Store.id == store_id))
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    owners = list(
        db.scalars(
            select(User)
            .where(User.store_id == store.id, User.telegram_chat_id.is_not(None))
            .order_by(User.id.asc())
        ).all()
    )
    for owner in owners:
        unlink_telegram_account(db, user=owner)

    record_audit_event(
        db,
        event_type="super_admin_telegram_disconnected",
        user_id=admin_user.id,
        store_id=store.id,
        request=request,
        details={"disconnected_accounts": len(owners)},
    )
    db.commit()
    primary_owner = db.scalar(
        select(User)
        .where(User.store_id == store.id, User.role.in_(["STORE_OWNER", "ADMIN"]))
        .order_by(User.id.asc())
    )
    return CentralTelegramShopItem(
        store_id=store.id,
        shop_name=store.name,
        owner_username=primary_owner.username if primary_owner else None,
        telegram_enabled=bool(getattr(store, "telegram_enabled", True)),
        telegram_connected=False,
        telegram_username=None,
        telegram_chat_masked=None,
        telegram_linked_at=None,
    )


@router.post(
    "/telegram/test",
    response_model=CentralTelegramTestResponse,
    dependencies=[Depends(require_csrf)],
)
def test_central_telegram_bot(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    admin_user: User = Depends(require_super_admin),
) -> CentralTelegramTestResponse:
    import httpx

    token = (cfg.telegram_bot_token or "").strip()
    if not token:
        return CentralTelegramTestResponse(
            ok=False,
            bot_username=(cfg.telegram_bot_username or "").strip() or None,
            detail="TELEGRAM_BOT_TOKEN is not configured in backend environment.",
        )
    ok = False
    bot_username = (cfg.telegram_bot_username or "").strip() or None
    detail = "Telegram getMe succeeded."
    try:
        resp = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=5.0)
        payload = resp.json() if resp.status_code == 200 else {}
        if resp.status_code == 200 and payload.get("ok"):
            ok = True
            bot_username = (payload.get("result") or {}).get("username") or bot_username
            detail = f"Connected to @{bot_username}" if bot_username else "Telegram bot reachable."
        else:
            detail = f"Telegram API returned HTTP {resp.status_code}."
    except Exception as exc:
        detail = f"Telegram reachability check failed ({type(exc).__name__})."

    record_audit_event(
        db,
        event_type="super_admin_telegram_tested",
        user_id=admin_user.id,
        store_id=admin_user.store_id,
        request=request,
        details={"ok": ok, "bot_username": bot_username},
    )
    db.commit()
    return CentralTelegramTestResponse(ok=ok, bot_username=bot_username, detail=detail)


@router.post(
    "/governance/test-admin-alert",
    response_model=AdminAlertTestResponse,
    dependencies=[Depends(require_csrf)],
)
def trigger_test_admin_alert(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    admin_user: User = Depends(require_super_admin),
) -> AdminAlertTestResponse:
    from app.services.platform_config import send_platform_admin_alert

    ok, detail = send_platform_admin_alert(
        db,
        cfg,
        title="Test Platform Alert",
        message=f"Triggered by Super Admin {admin_user.username}. Alert routing is active.",
    )
    record_audit_event(
        db,
        event_type="super_admin_alert_tested",
        user_id=admin_user.id,
        store_id=admin_user.store_id,
        request=request,
        details={"ok": ok},
    )
    db.commit()
    return AdminAlertTestResponse(ok=ok, detail=detail)


@router.post(
    "/shops/{shop_id}/impersonate",
    response_model=ShopImpersonateResponse,
    dependencies=[Depends(require_csrf)],
)
def impersonate_shop_read_only(
    shop_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> ShopImpersonateResponse:
    import time
    from app.core.security import generate_csrf_token

    store = db.scalar(select(Store).where(Store.id == shop_id))
    if store is None:
        raise HTTPException(status_code=404, detail="Shop not found.")
    target_user = db.scalar(
        select(User)
        .where(User.store_id == store.id, User.is_active.is_(True))
        .order_by(User.id.asc())
    )
    if target_user is None:
        raise HTTPException(status_code=400, detail="No active user found for this shop.")

    expires_at = int(time.time()) + 900
    request.session["impersonated_user_id"] = target_user.id
    request.session["impersonated_store_id"] = store.id
    request.session["impersonated_store_name"] = store.name
    request.session["impersonation_expires_at"] = expires_at
    request.session["csrf_token"] = generate_csrf_token()

    record_audit_event(
        db,
        event_type="super_admin_impersonation_started",
        user_id=admin_user.id,
        store_id=store.id,
        request=request,
        details={"target_user_id": target_user.id, "expires_at": expires_at},
    )
    db.commit()
    return ShopImpersonateResponse(
        ok=True,
        store_id=store.id,
        store_name=store.name,
        expires_at=expires_at,
    )


@router.get("/subscriptions/payments", response_model=list[SubscriptionPaymentOut])
def list_subscription_payments(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SubscriptionPaymentOut]:
    from app.models import SubscriptionPayment

    rows = db.execute(
        select(SubscriptionPayment, Store.name)
        .join(Store, Store.id == SubscriptionPayment.store_id)
        .order_by(SubscriptionPayment.created_at.desc(), SubscriptionPayment.id.desc())
        .limit(limit)
    ).all()
    return [
        SubscriptionPaymentOut(
            id=p.id,
            store_id=p.store_id,
            shop_name=shop_name,
            plan_code=p.plan_code,
            amount_paise=p.amount_paise,
            payment_reference=p.payment_reference,
            gst_invoice_number=p.gst_invoice_number,
            valid_until=p.valid_until,
            notes=p.notes,
            created_at=p.created_at,
        )
        for p, shop_name in rows
    ]


@router.post(
    "/subscriptions/{store_id}/payments",
    response_model=SubscriptionPaymentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def record_subscription_payment(
    store_id: int,
    payload: SubscriptionPaymentCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_super_admin),
) -> SubscriptionPaymentOut:
    from app.models import SubscriptionPayment

    store = db.scalar(select(Store).where(Store.id == store_id))
    if store is None:
        raise HTTPException(status_code=404, detail="Shop not found.")
    plan_code = payload.plan_code.strip().upper()
    rec = SubscriptionPayment(
        store_id=store.id,
        plan_code=plan_code,
        amount_paise=payload.amount_paise,
        payment_reference=payload.payment_reference.strip(),
        gst_invoice_number=(payload.gst_invoice_number or "").strip() or None,
        valid_until=payload.valid_until,
        notes=(payload.notes or "").strip() or None,
        recorded_by=admin_user.id,
    )
    db.add(rec)
    db.flush()
    record_audit_event(
        db,
        event_type="super_admin_subscription_payment_recorded",
        user_id=admin_user.id,
        store_id=store.id,
        request=request,
        details={
            "payment_id": rec.id,
            "plan_code": plan_code,
            "amount_paise": payload.amount_paise,
            "valid_until": payload.valid_until,
        },
    )
    db.commit()
    db.refresh(rec)
    return SubscriptionPaymentOut(
        id=rec.id,
        store_id=rec.store_id,
        shop_name=store.name,
        plan_code=rec.plan_code,
        amount_paise=rec.amount_paise,
        payment_reference=rec.payment_reference,
        gst_invoice_number=rec.gst_invoice_number,
        valid_until=rec.valid_until,
        notes=rec.notes,
        created_at=rec.created_at,
    )
