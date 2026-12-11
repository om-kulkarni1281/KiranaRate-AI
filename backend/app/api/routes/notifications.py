"""Alerts, notification history, preferences, Telegram linking, and webhook API routes."""

from __future__ import annotations

import json
from typing import Dict, List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_app_settings, get_db, require_csrf, require_current_user
from app.core.config import Settings
from app.core.security import enforce_rate_limit
from app.models import (
    AlertStatus,
    NotificationFrequency,
    NotificationLog,
    NotificationStatus,
    PriceAlert,
    Product,
    User,
)
from app.providers.notifications import (
    NotificationError,
    NotificationMessage,
    NotificationProvider,
    TelegramNotificationProvider,
)
from app.schemas.notifications import (
    NotificationLogBriefOut,
    NotificationLogListResponse,
    NotificationLogOut,
    NotificationPreferenceOut,
    NotificationPreferenceUpdateRequest,
    PriceAlertListResponse,
    PriceAlertOut,
    TelegramLinkTokenResponse,
    TelegramVerifyUpdatesResponse,
    TestNotificationResponse,
    UpdateAlertStatusRequest,
)
from app.services.audit_log import record_audit_event
from app.services.notification_service import (
    deliver_pending_notifications,
    send_test_notification,
)
from app.services.procurement_intel import HISTORICAL_DISCLAIMER
from app.services.telegram_linking import (
    consume_telegram_link_token,
    defer_telegram_onboarding,
    extract_link_token_from_text,
    get_or_create_preferences,
    get_telegram_onboarding_state,
    issue_telegram_link_token,
    mask_chat_id,
    parse_categories_json,
    unlink_telegram_account,
    verify_telegram_webhook_secret,
)

router = APIRouter(tags=["notifications"])


def _get_notification_provider(request: Request) -> NotificationProvider:
    return request.app.state.notification_provider


def _to_log_out(row: NotificationLog) -> NotificationLogOut:
    return NotificationLogOut(
        id=row.id,
        alert_id=row.alert_id,
        event_type=row.event_type,
        channel=row.channel,
        recipient_masked=mask_chat_id(row.recipient) or "—",
        status=row.status,
        attempt_count=row.attempt_count,
        max_attempts=row.max_attempts,
        next_retry_at=row.next_retry_at,
        last_attempt_at=row.last_attempt_at,
        sent_at=row.sent_at,
        external_message_id=row.external_message_id,
        payload_preview=row.payload_preview,
        error_message=row.error_message,
        created_at=row.created_at,
    )


def _to_alert_out(alert: PriceAlert) -> PriceAlertOut:
    latest_log = None
    if alert.notifications:
        newest = max(alert.notifications, key=lambda n: (n.created_at, n.id))
        latest_log = NotificationLogBriefOut(
            id=newest.id,
            status=newest.status,
            attempt_count=newest.attempt_count,
            sent_at=newest.sent_at,
            error_message=newest.error_message,
        )

    return PriceAlertOut(
        id=alert.id,
        alert_type=alert.alert_type,
        product_id=alert.product_id,
        product_name=alert.product.name,
        sku_code=alert.product.sku_code,
        pack_size_label=alert.product.pack_size_label,
        category=alert.product.category,
        canonical_unit_key=alert.canonical_unit_key,
        high_supplier_id=alert.high_supplier_id,
        high_supplier_name=alert.high_supplier.name,
        low_supplier_id=alert.low_supplier_id,
        low_supplier_name=alert.low_supplier.name,
        high_unit_price_paise=alert.high_unit_price_paise,
        low_unit_price_paise=alert.low_unit_price_paise,
        baseline_unit_price_paise=alert.baseline_unit_price_paise,
        price_diff_paise=alert.price_diff_paise,
        pct_diff=alert.pct_diff,
        high_purchase_date=alert.high_purchase_date,
        low_purchase_date=alert.low_purchase_date,
        explanation=alert.explanation,
        status=alert.status,
        created_at=alert.created_at,
        latest_notification=latest_log,
    )


def _build_preference_out(
    db: Session,
    *,
    user: User,
    cfg: Settings,
    provider: NotificationProvider,
) -> NotificationPreferenceOut:
    pref = get_or_create_preferences(db, user_id=user.id, cfg=cfg)
    raw_cats = db.scalars(
        select(Product.category)
        .where(Product.is_active.is_(True), Product.category.is_not(None))
        .distinct()
        .order_by(Product.category.asc())
    ).all()
    available_categories = [c.strip() for c in raw_cats if c and c.strip()]

    bot_username = cfg.telegram_bot_username.strip() or None
    if bot_username is None and cfg.notification_provider.lower() == "mock":
        bot_username = provider.get_bot_username()

    show_modal, deferred = get_telegram_onboarding_state(db, user=user)

    return NotificationPreferenceOut(
        telegram_enabled=pref.telegram_enabled,
        min_price_diff_pct=pref.min_price_diff_pct,
        min_price_diff_paise=pref.min_price_diff_paise,
        frequency=NotificationFrequency(pref.frequency),
        preferred_categories=parse_categories_json(pref.preferred_categories_json),
        quiet_hours_enabled=pref.quiet_hours_enabled,
        quiet_hours_start=pref.quiet_hours_start,
        quiet_hours_end=pref.quiet_hours_end,
        timezone_name=pref.timezone_name,
        max_alerts_per_day=pref.max_alerts_per_day,
        telegram_connected=bool((user.telegram_chat_id or "").strip()),
        telegram_username=user.telegram_username,
        telegram_chat_masked=mask_chat_id(user.telegram_chat_id),
        telegram_linked_at=user.telegram_linked_at,
        notification_provider=cfg.notification_provider,
        bot_token_configured=bool(cfg.telegram_bot_token.strip()),
        webhook_secret_configured=bool(cfg.telegram_webhook_secret.strip()),
        bot_username=bot_username,
        available_categories=available_categories,
        show_telegram_onboarding_modal=show_modal,
        telegram_onboarding_deferred=deferred,
    )


@router.get("/alerts", response_model=PriceAlertListResponse)
def list_alerts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> PriceAlertListResponse:
    raw_q = select(PriceAlert.status, func.count())
    if _user.store_id is not None:
        raw_q = raw_q.where(PriceAlert.store_id == _user.store_id)
    raw_counts = db.execute(raw_q.group_by(PriceAlert.status)).all()
    counts: Dict[str, int] = {st.value: 0 for st in AlertStatus}
    total_all = 0
    for st, cnt in raw_counts:
        counts[st.value] = int(cnt)
        total_all += int(cnt)
    counts["ALL"] = total_all

    stmt = (
        select(PriceAlert)
        .options(
            selectinload(PriceAlert.product),
            selectinload(PriceAlert.high_supplier),
            selectinload(PriceAlert.low_supplier),
            selectinload(PriceAlert.notifications),
        )
        .order_by(PriceAlert.created_at.desc(), PriceAlert.id.desc())
    )
    if _user.store_id is not None:
        stmt = stmt.where(PriceAlert.store_id == _user.store_id)

    if status_filter and status_filter.upper() != "ALL":
        try:
            enum_st = AlertStatus(status_filter.upper())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid alert status filter.",
            ) from exc
        stmt = stmt.where(PriceAlert.status == enum_st)

    total_matching = int(
        db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    )
    paged = list(db.scalars(stmt.limit(limit).offset(offset)).all())
    return PriceAlertListResponse(
        items=[_to_alert_out(al) for al in paged],
        total=total_matching,
        status_counts=counts,
        disclaimer=HISTORICAL_DISCLAIMER,
    )


@router.patch(
    "/alerts/{alert_id}/status",
    response_model=PriceAlertOut,
    dependencies=[Depends(require_csrf)],
)
def update_alert_status(
    alert_id: int,
    payload: UpdateAlertStatusRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> PriceAlertOut:
    al_stmt = (
        select(PriceAlert)
        .options(
            selectinload(PriceAlert.product),
            selectinload(PriceAlert.high_supplier),
            selectinload(PriceAlert.low_supplier),
            selectinload(PriceAlert.notifications),
        )
        .where(PriceAlert.id == alert_id)
    )
    if _user.store_id is not None:
        al_stmt = al_stmt.where(PriceAlert.store_id == _user.store_id)
    alert = db.scalar(al_stmt)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Price alert not found.")

    alert.status = payload.status
    db.commit()
    db.refresh(alert)
    return _to_alert_out(alert)


@router.get("/notifications/logs", response_model=NotificationLogListResponse)
def list_notification_logs(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> NotificationLogListResponse:
    nl_q = select(NotificationLog.status, func.count())
    if _user.store_id is not None:
        nl_q = nl_q.where(NotificationLog.store_id == _user.store_id)
    raw_counts = db.execute(nl_q.group_by(NotificationLog.status)).all()
    counts: Dict[str, int] = {st.value: 0 for st in NotificationStatus}
    total_all = 0
    for st, cnt in raw_counts:
        counts[st.value] = int(cnt)
        total_all += int(cnt)
    counts["ALL"] = total_all

    stmt = select(NotificationLog).order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc())
    if _user.store_id is not None:
        stmt = stmt.where(NotificationLog.store_id == _user.store_id)
    if status_filter and status_filter.upper() != "ALL":
        try:
            enum_st = NotificationStatus(status_filter.upper())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid notification log status filter.",
            ) from exc
        stmt = stmt.where(NotificationLog.status == enum_st)

    total_matching = int(
        db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    )
    paged = list(db.scalars(stmt.limit(limit).offset(offset)).all())
    return NotificationLogListResponse(
        items=[_to_log_out(row) for row in paged],
        total=total_matching,
        status_counts=counts,
    )


@router.post(
    "/notifications/logs/{log_id}/retry",
    response_model=NotificationLogOut,
    dependencies=[Depends(require_csrf)],
)
def retry_notification_log(
    log_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> NotificationLogOut:
    row_stmt = select(NotificationLog).where(NotificationLog.id == log_id)
    if _user.store_id is not None:
        row_stmt = row_stmt.where(NotificationLog.store_id == _user.store_id)
    row = db.scalar(row_stmt)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification log not found."
        )
    if row.status == NotificationStatus.SENT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Already sent notifications cannot be resent.",
        )

    row.status = NotificationStatus.PENDING
    row.next_retry_at = None
    row.locked_at = None
    if row.attempt_count >= row.max_attempts:
        row.max_attempts = row.attempt_count + 1
    db.commit()
    db.refresh(row)

    background_tasks.add_task(
        deliver_pending_notifications,
        session_factory=request.app.state.session_factory,
        provider=request.app.state.notification_provider,
        cfg=cfg,
        log_ids=[row.id],
        ignore_schedule=True,
    )
    return _to_log_out(row)


@router.get("/notifications/preferences", response_model=NotificationPreferenceOut)
def get_notification_preferences(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> NotificationPreferenceOut:
    return _build_preference_out(
        db, user=user, cfg=cfg, provider=_get_notification_provider(request)
    )


@router.put(
    "/notifications/preferences",
    response_model=NotificationPreferenceOut,
    dependencies=[Depends(require_csrf)],
)
def update_notification_preferences(
    payload: NotificationPreferenceUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> NotificationPreferenceOut:
    pref = get_or_create_preferences(db, user_id=user.id, cfg=cfg)
    pref.telegram_enabled = payload.telegram_enabled
    pref.min_price_diff_pct = payload.min_price_diff_pct
    pref.min_price_diff_paise = payload.min_price_diff_paise
    pref.frequency = payload.frequency.value
    pref.preferred_categories_json = json.dumps(payload.preferred_categories)
    pref.quiet_hours_enabled = payload.quiet_hours_enabled
    pref.quiet_hours_start = payload.quiet_hours_start
    pref.quiet_hours_end = payload.quiet_hours_end
    pref.max_alerts_per_day = payload.max_alerts_per_day
    db.commit()
    db.refresh(pref)
    return _build_preference_out(
        db, user=user, cfg=cfg, provider=_get_notification_provider(request)
    )


@router.post(
    "/notifications/telegram/link-token",
    response_model=TelegramLinkTokenResponse,
    dependencies=[Depends(require_csrf)],
)
def generate_telegram_link_token(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> TelegramLinkTokenResponse:
    if (user.role or "").upper() == "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Super Admin accounts do not use store-level Telegram invoice linking. "
                "Connect a Store Owner account instead, or configure Admin Telegram Alerts in Platform Settings."
            ),
        )
    enforce_rate_limit(
        request,
        scope="telegram_link_token",
        max_requests=20,
        enabled=cfg.rate_limit_enabled,
    )
    raw_token, expires_at = issue_telegram_link_token(
        db,
        user_id=user.id,
        ttl_minutes=cfg.telegram_link_ttl_minutes,
    )
    provider = _get_notification_provider(request)
    raw_bot_username = cfg.telegram_bot_username.strip() or provider.get_bot_username() or ""
    bot_username = raw_bot_username.lstrip("@").strip() or None
    deep_link_url = (
        f"https://t.me/{bot_username}?start={raw_token}" if bot_username else None
    )
    return TelegramLinkTokenResponse(
        verification_token=raw_token,
        start_command=f"/start {raw_token}",
        expires_at=expires_at,
        bot_username=bot_username,
        deep_link_url=deep_link_url,
    )


@router.post(
    "/notifications/telegram/verify-updates",
    response_model=TelegramVerifyUpdatesResponse,
    dependencies=[Depends(require_csrf)],
)
def poll_telegram_updates_for_link(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_current_user),
) -> TelegramVerifyUpdatesResponse:
    """Optional local-dev helper that inspects bot getUpdates for a valid /start token."""
    if (user.role or "").upper() == "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin accounts do not use store-level Telegram invoice linking.",
        )
    db.refresh(user)
    if (user.telegram_chat_id or "").strip():
        return TelegramVerifyUpdatesResponse(
            linked=True,
            telegram_username=user.telegram_username,
            telegram_chat_masked=mask_chat_id(user.telegram_chat_id),
            message="Telegram Connected Successfully!",
        )

    provider = _get_notification_provider(request)
    if not isinstance(provider, TelegramNotificationProvider):
        return TelegramVerifyUpdatesResponse(
            linked=bool(user.telegram_chat_id),
            telegram_username=user.telegram_username,
            telegram_chat_masked=mask_chat_id(user.telegram_chat_id),
            message="Active notification provider is mock; submit linking webhook in tests or enable Telegram.",
        )

    try:
        updates = provider.fetch_recent_start_updates()
    except NotificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    for evt in reversed(updates):
        token = extract_link_token_from_text(evt.text)
        if not token:
            continue
        ok, _, linked_user = consume_telegram_link_token(
            db,
            raw_token=token,
            chat_id=evt.chat_id,
            username=evt.username,
        )
        if ok and linked_user is not None:
            try:
                provider.send_message(
                    NotificationMessage(
                        recipient=evt.chat_id,
                        text="<b>KiranaIQ Linked!</b>\nYour Telegram account is now connected for procurement alerts.",
                        dedup_key=f"link-ack:{evt.update_id}",
                    )
                )
            except NotificationError:
                pass
            record_audit_event(
                db,
                event_type="telegram_linked",
                user_id=linked_user.id,
                store_id=linked_user.store_id,
                request=request,
                commit=True,
            )
            return TelegramVerifyUpdatesResponse(
                linked=True,
                telegram_username=linked_user.telegram_username,
                telegram_chat_masked=mask_chat_id(linked_user.telegram_chat_id),
                message="Telegram Connected Successfully!",
            )

    return TelegramVerifyUpdatesResponse(
        linked=bool(user.telegram_chat_id),
        telegram_username=user.telegram_username,
        telegram_chat_masked=mask_chat_id(user.telegram_chat_id),
        message="No matching active /start token found in recent bot messages yet.",
    )


@router.delete(
    "/notifications/telegram/link",
    response_model=NotificationPreferenceOut,
    dependencies=[Depends(require_csrf)],
)
def disconnect_telegram(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> NotificationPreferenceOut:
    updated = unlink_telegram_account(db, user=user)
    record_audit_event(
        db,
        event_type="telegram_unlinked",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
        commit=True,
    )
    return _build_preference_out(
        db, user=updated, cfg=cfg, provider=_get_notification_provider(request)
    )


@router.post(
    "/notifications/telegram/onboarding/defer",
    response_model=NotificationPreferenceOut,
    dependencies=[Depends(require_csrf)],
)
def defer_telegram_onboarding_route(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> NotificationPreferenceOut:
    defer_telegram_onboarding(db, user=user)
    return _build_preference_out(
        db, user=user, cfg=cfg, provider=_get_notification_provider(request)
    )


@router.post(
    "/notifications/test",
    response_model=TestNotificationResponse,
    dependencies=[Depends(require_csrf)],
)
def trigger_test_notification(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> TestNotificationResponse:
    enforce_rate_limit(
        request,
        scope="telegram_test",
        max_requests=15,
        enabled=cfg.rate_limit_enabled,
    )
    provider = _get_notification_provider(request)
    try:
        log_row = send_test_notification(
            session_factory=request.app.state.session_factory,
            provider=provider,
            cfg=cfg,
            user=user,
        )
    except NotificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    delivered = log_row.status == NotificationStatus.SENT
    msg = (
        "Test notification delivered successfully."
        if delivered
        else (log_row.error_message or "Test notification failed.")
    )
    return TestNotificationResponse(
        log=_to_log_out(log_row),
        delivered=delivered,
        message=msg,
    )


@router.post("/webhooks/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(
        default=None, alias="X-Telegram-Bot-Api-Secret-Token"
    ),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    """Fail-closed Telegram Bot webhook endpoint verified with constant-time secret comparison."""
    if not verify_telegram_webhook_secret(
        expected_secret=cfg.telegram_webhook_secret,
        header_secret=x_telegram_bot_api_secret_token,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing Telegram webhook secret.",
        )

    try:
        update_payload = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON webhook body."
        ) from exc

    if not isinstance(update_payload, dict):
        return {"ok": True, "handled": False}

    message = update_payload.get("message") or update_payload.get("edited_message")
    if not isinstance(message, dict):
        return {"ok": True, "handled": False}

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = str(message.get("text") or "").strip()
    if chat_id is None or not text:
        return {"ok": True, "handled": False}

    token = extract_link_token_from_text(text)
    if not token:
        return {"ok": True, "handled": False}

    username = chat.get("username") or (message.get("from") or {}).get("username")
    ok, msg, _linked_user = consume_telegram_link_token(
        db,
        raw_token=token,
        chat_id=str(chat_id),
        username=str(username) if username else None,
    )

    provider = _get_notification_provider(request)
    reply_text = (
        "<b>KiranaIQ Linked!</b>\nYour Telegram account is now verified for price alerts."
        if ok
        else f"<b>Linking Failed:</b> {msg}"
    )
    try:
        provider.send_message(
            NotificationMessage(
                recipient=str(chat_id),
                text=reply_text,
                dedup_key=f"webhook-reply:{update_payload.get('update_id', '0')}:{chat_id}",
            )
        )
    except NotificationError:
        pass

    return {"ok": True, "handled": True, "linked": ok}
