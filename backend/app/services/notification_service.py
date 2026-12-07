"""Reliable notification queueing, quiet-hours scheduling, retries, and digest delivery."""

from __future__ import annotations

import html
import logging
import uuid
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.core.config import Settings
from app.models import (
    AlertTriggerType,
    NotificationFrequency,
    NotificationLog,
    NotificationPreference,
    NotificationStatus,
    PriceAlert,
    Store,
    User,
)
from app.providers.notifications import (
    NotificationError,
    NotificationMessage,
    NotificationProvider,
    sanitize_notification_error,
)
from app.services.alert_engine import evaluate_price_alerts_for_purchases
from app.services.procurement_intel import HISTORICAL_DISCLAIMER
from app.services.telegram_linking import (
    ensure_utc,
    get_active_owner_and_preference,
    parse_categories_json,
)

logger = logging.getLogger(__name__)

_IST = ZoneInfo("Asia/Kolkata")
_STALE_LOCK_SECONDS = 120
_MAX_BACKOFF_SECONDS = 3600


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_inr(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"


def _parse_hhmm(value: str, fallback: str) -> dt_time:
    raw = (value or fallback).strip()
    try:
        hh_s, mm_s = raw.split(":")
        return dt_time(hour=int(hh_s), minute=int(mm_s))
    except Exception:
        fh, fm = fallback.split(":")
        return dt_time(hour=int(fh), minute=int(fm))


def _owner_zone(pref: NotificationPreference) -> ZoneInfo:
    try:
        return ZoneInfo(pref.timezone_name or "Asia/Kolkata")
    except Exception:
        return _IST


def is_within_quiet_hours(now_utc: datetime, pref: NotificationPreference) -> bool:
    """Evaluate HH:MM quiet hours in the shop owner's timezone (handles midnight wrap)."""
    if not pref.quiet_hours_enabled:
        return False
    tz = _owner_zone(pref)
    local_dt = ensure_utc(now_utc).astimezone(tz)
    current_t = local_dt.timetz().replace(tzinfo=None)
    start_t = _parse_hhmm(pref.quiet_hours_start, "22:00")
    end_t = _parse_hhmm(pref.quiet_hours_end, "07:00")
    if start_t == end_t:
        return False
    if start_t < end_t:
        return start_t <= current_t < end_t
    # Overnight window (e.g., 22:00 -> 07:00)
    return current_t >= start_t or current_t < end_t


def _quiet_hours_end_utc(now_utc: datetime, pref: NotificationPreference) -> datetime:
    tz = _owner_zone(pref)
    local_dt = ensure_utc(now_utc).astimezone(tz)
    end_t = _parse_hhmm(pref.quiet_hours_end, "07:00")
    start_t = _parse_hhmm(pref.quiet_hours_start, "22:00")
    candidate_date = local_dt.date()
    if start_t > end_t and local_dt.timetz().replace(tzinfo=None) >= start_t:
        candidate_date = candidate_date + timedelta(days=1)
    elif start_t < end_t and local_dt.timetz().replace(tzinfo=None) >= end_t:
        candidate_date = candidate_date + timedelta(days=1)
    local_end = datetime.combine(candidate_date, end_t, tzinfo=tz)
    return local_end.astimezone(timezone.utc)


def compute_initial_schedule_utc(
    now_utc: datetime,
    pref: NotificationPreference,
) -> datetime:
    """Determine earliest allowed delivery timestamp respecting frequency and quiet hours."""
    tz = _owner_zone(pref)
    utc_ref = ensure_utc(now_utc)
    local_now = utc_ref.astimezone(tz)

    freq = pref.frequency or NotificationFrequency.IMMEDIATE.value
    if freq == NotificationFrequency.HOURLY_DIGEST.value:
        next_local = (local_now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
        candidate_utc = next_local.astimezone(timezone.utc)
    elif freq == NotificationFrequency.DAILY_DIGEST.value:
        digest_today = datetime.combine(local_now.date(), dt_time(9, 0), tzinfo=tz)
        candidate_local = digest_today if local_now < digest_today else digest_today + timedelta(days=1)
        candidate_utc = candidate_local.astimezone(timezone.utc)
    else:
        candidate_utc = utc_ref

    if is_within_quiet_hours(candidate_utc, pref):
        return _quiet_hours_end_utc(candidate_utc, pref)
    return candidate_utc


def compute_retry_backoff_seconds(attempt_number: int, base_seconds: int = 30) -> int:
    """Bounded exponential backoff: base * 2^(attempt-1), capped at 1 hour."""
    exponent = max(0, attempt_number - 1)
    return min(_MAX_BACKOFF_SECONDS, max(1, base_seconds) * (2**exponent))


def format_single_alert_html(alert: PriceAlert) -> str:
    product_name = html.escape(alert.product.name)
    pack_label = html.escape(alert.product.pack_size_label)
    high_sup = html.escape(alert.high_supplier.name)
    low_sup = html.escape(alert.low_supplier.name)
    unit_key = html.escape(alert.canonical_unit_key)
    diff_inr = _format_inr(alert.price_diff_paise)
    pct_str = f"{alert.pct_diff:.2f}%"

    if alert.alert_type == AlertTriggerType.SUPPLIER_GAP.value:
        header = "<b>KiranaIQ Price Alert — Supplier Rate Difference</b>"
        comp_lines = (
            f"• <b>Higher Rate:</b> {high_sup} — {_format_inr(alert.high_unit_price_paise)}/{unit_key} ({alert.high_purchase_date.isoformat()})\n"
            f"• <b>Lower Historical Rate:</b> {low_sup} — {_format_inr(alert.low_unit_price_paise)}/{unit_key} ({alert.low_purchase_date.isoformat()})"
        )
    else:
        header = "<b>KiranaIQ Price Alert — Historical Rate Variance</b>"
        comp_lines = (
            f"• <b>Recorded Rate:</b> {high_sup} — {_format_inr(alert.high_unit_price_paise)}/{unit_key} ({alert.high_purchase_date.isoformat()})\n"
            f"• <b>Historical Baseline Avg:</b> {_format_inr(alert.low_unit_price_paise)}/{unit_key} (lowest ref: {low_sup} on {alert.low_purchase_date.isoformat()})"
        )

    return (
        f"{header}\n\n"
        f"<b>Product:</b> {product_name} ({pack_label})\n"
        f"{comp_lines}\n"
        f"• <b>Difference:</b> {diff_inr}/{unit_key} ({pct_str})\n\n"
        f"<i>{html.escape(HISTORICAL_DISCLAIMER)}</i>"
    )


def format_digest_html(alerts: Sequence[PriceAlert]) -> str:
    if len(alerts) == 1:
        return format_single_alert_html(alerts[0])
    lines = [f"<b>KiranaIQ Procurement Digest ({len(alerts)} Price Alerts)</b>\n"]
    for idx, al in enumerate(alerts[:10], start=1):
        lines.append(
            f"{idx}. <b>{html.escape(al.product.name)}</b> ({html.escape(al.product.pack_size_label)}): "
            f"{html.escape(al.high_supplier.name)} {_format_inr(al.high_unit_price_paise)} vs "
            f"{html.escape(al.low_supplier.name)} {_format_inr(al.low_unit_price_paise)}/{html.escape(al.canonical_unit_key)} "
            f"(diff {_format_inr(al.price_diff_paise)}, {al.pct_diff:.2f}%)"
        )
    if len(alerts) > 10:
        lines.append(f"…and {len(alerts) - 10} more alerts in your KiranaIQ Alerts view.")
    lines.append(f"\n<i>{html.escape(HISTORICAL_DISCLAIMER)}</i>")
    return "\n".join(lines)


def _category_allowed(alert: PriceAlert, preferred_categories: List[str]) -> bool:
    if not preferred_categories:
        return True
    prod_cat = (alert.product.category or "").strip().lower()
    if not prod_cat:
        return False
    allowed = {c.strip().lower() for c in preferred_categories if c.strip()}
    return prod_cat in allowed


def enqueue_notifications_for_alerts(
    db: Session,
    *,
    alert_ids: Sequence[int],
    cfg: Settings,
    now_utc: Optional[datetime] = None,
) -> List[NotificationLog]:
    """Queue idempotent NotificationLog entries for eligible price alerts (scoped per store)."""
    if not alert_ids:
        return []

    alerts = list(
        db.scalars(
            select(PriceAlert)
            .options(
                selectinload(PriceAlert.product),
                selectinload(PriceAlert.high_supplier),
                selectinload(PriceAlert.low_supplier),
            )
            .where(PriceAlert.id.in_(list(alert_ids)))
            .order_by(PriceAlert.id.asc())
        ).all()
    )
    if not alerts:
        return []

    ref_now = ensure_utc(now_utc or _utc_now())
    created_logs: List[NotificationLog] = []

    alerts_by_store: Dict[Optional[int], List[PriceAlert]] = {}
    for al in alerts:
        alerts_by_store.setdefault(al.store_id, []).append(al)

    for alert_store_id, store_alerts in alerts_by_store.items():
        owner_bundle = get_active_owner_and_preference(db, cfg, store_id=alert_store_id)
        if owner_bundle is None:
            continue
        owner, pref = owner_bundle
        if not pref.telegram_enabled or not (owner.telegram_chat_id or "").strip():
            continue
        if owner.store_id is not None:
            st = db.scalar(select(Store).where(Store.id == owner.store_id))
            if st is not None and not getattr(st, "telegram_enabled", True):
                continue

        preferred_cats = parse_categories_json(pref.preferred_categories_json)
        recipient = owner.telegram_chat_id.strip()
        local_day_start = datetime.combine(
            ref_now.astimezone(_owner_zone(pref)).date(),
            dt_time.min,
            tzinfo=_owner_zone(pref),
        ).astimezone(timezone.utc)
        today_count = int(
            db.scalar(
                select(func.count())
                .select_from(NotificationLog)
                .where(
                    NotificationLog.event_type == "PRICE_ALERT",
                    NotificationLog.recipient == recipient,
                    NotificationLog.created_at >= local_day_start,
                )
            )
            or 0
        )
        scheduled_at = compute_initial_schedule_utc(ref_now, pref)

        for alert in store_alerts:
            if today_count >= pref.max_alerts_per_day:
                break
            if not _category_allowed(alert, preferred_cats):
                continue

            dedup_key = f"telegram:alert:{alert.id}:user:{owner.id}"
            if db.scalar(select(NotificationLog).where(NotificationLog.dedup_key == dedup_key)) is not None:
                continue

            preview = (
                f"{alert.product.name} ({alert.product.pack_size_label}): "
                f"{alert.high_supplier.name} vs {alert.low_supplier.name} "
                f"({_format_inr(alert.price_diff_paise)} / {alert.pct_diff:.2f}%)"
            )[:500]
            log_row = NotificationLog(
                store_id=alert.store_id,
                alert_id=alert.id,
                event_type="PRICE_ALERT",
                channel="telegram",
                recipient=recipient,
                dedup_key=dedup_key,
                status=NotificationStatus.PENDING,
                attempt_count=0,
                max_attempts=4,
                next_retry_at=scheduled_at,
                payload_preview=preview,
            )
            try:
                with db.begin_nested():
                    db.add(log_row)
                    db.flush()
                created_logs.append(log_row)
                today_count += 1
            except IntegrityError:
                continue

    if created_logs:
        db.commit()
        for item in created_logs:
            db.refresh(item)
    return created_logs


def recover_interrupted_notifications(db: Session) -> int:
    """Release stale worker locks on PENDING notifications after an unclean shutdown."""
    res = db.execute(
        update(NotificationLog)
        .where(
            NotificationLog.status == NotificationStatus.PENDING,
            NotificationLog.locked_at.is_not(None),
        )
        .values(locked_at=None)
    )
    db.commit()
    return int(res.rowcount or 0)


def _claim_log_ids(db: Session, log_ids: Sequence[int], now_utc: datetime) -> List[int]:
    stale_cutoff = now_utc - timedelta(seconds=_STALE_LOCK_SECONDS)
    claimed: List[int] = []
    for lid in log_ids:
        res = db.execute(
            update(NotificationLog)
            .where(
                NotificationLog.id == lid,
                NotificationLog.status == NotificationStatus.PENDING,
                (NotificationLog.locked_at.is_(None) | (NotificationLog.locked_at < stale_cutoff)),
            )
            .values(locked_at=now_utc)
        )
        if (res.rowcount or 0) == 1:
            claimed.append(lid)
    db.commit()
    return claimed


def deliver_pending_notifications(
    *,
    session_factory: sessionmaker[Session],
    provider: NotificationProvider,
    cfg: Settings,
    log_ids: Optional[Sequence[int]] = None,
    now_utc: Optional[datetime] = None,
    backoff_base_seconds: int = 30,
    ignore_schedule: bool = False,
) -> int:
    """Deliver due PENDING notifications safely outside DB transactions with exponential backoff."""
    ref_now = ensure_utc(now_utc or _utc_now())
    stale_cutoff = ref_now - timedelta(seconds=_STALE_LOCK_SECONDS)

    with session_factory() as db:
        owner_bundle = get_active_owner_and_preference(db, cfg)
        pref = owner_bundle[1] if owner_bundle else None

        stmt = select(NotificationLog).where(
            NotificationLog.status == NotificationStatus.PENDING,
            (NotificationLog.locked_at.is_(None) | (NotificationLog.locked_at < stale_cutoff)),
        )
        if log_ids is not None:
            stmt = stmt.where(NotificationLog.id.in_(list(log_ids)))
        elif not ignore_schedule:
            stmt = stmt.where(
                (NotificationLog.next_retry_at.is_(None))
                | (NotificationLog.next_retry_at <= ref_now)
            )
        due_rows = list(db.scalars(stmt.order_by(NotificationLog.id.asc())).all())
        if not due_rows:
            return 0

        # Defer if currently inside owner quiet hours (unless an explicit test notification)
        alert_due_ids: List[int] = []
        deferred_ids: List[int] = []
        test_due_ids: List[int] = []

        for row in due_rows:
            if row.event_type == "TEST_NOTIFICATION":
                test_due_ids.append(row.id)
            else:
                if pref is not None and not pref.telegram_enabled:
                    deferred_ids.append(row.id)
                elif pref is not None and not ignore_schedule and is_within_quiet_hours(ref_now, pref):
                    deferred_ids.append(row.id)
                else:
                    alert_due_ids.append(row.id)

        if deferred_ids and pref is not None and is_within_quiet_hours(ref_now, pref):
            defer_until = _quiet_hours_end_utc(ref_now, pref)
            db.execute(
                update(NotificationLog)
                .where(NotificationLog.id.in_(deferred_ids), NotificationLog.status == NotificationStatus.PENDING)
                .values(next_retry_at=defer_until)
            )
            db.commit()

        target_ids = test_due_ids + alert_due_ids
        if not target_ids:
            return 0

        claimed_ids = _claim_log_ids(db, target_ids, ref_now)
        if not claimed_ids:
            return 0

        claimed_logs = list(
            db.scalars(
                select(NotificationLog)
                .options(
                    selectinload(NotificationLog.alert).selectinload(PriceAlert.product),
                    selectinload(NotificationLog.alert).selectinload(PriceAlert.high_supplier),
                    selectinload(NotificationLog.alert).selectinload(PriceAlert.low_supplier),
                )
                .where(NotificationLog.id.in_(claimed_ids))
                .order_by(NotificationLog.id.asc())
            ).all()
        )

        # Build outbound messages (batch digest alerts per recipient when frequency != IMMEDIATE)
        is_digest = pref is not None and pref.frequency in (
            NotificationFrequency.HOURLY_DIGEST.value,
            NotificationFrequency.DAILY_DIGEST.value,
        )
        batches: List[Tuple[List[int], NotificationMessage]] = []
        digest_groups: Dict[str, List[NotificationLog]] = {}

        for row in claimed_logs:
            if row.event_type == "TEST_NOTIFICATION":
                msg = NotificationMessage(
                    recipient=row.recipient,
                    text=(
                        "<b>KiranaIQ Telegram Connection Test</b>\n\n"
                        "Your Telegram bot notification channel is connected and working.\n"
                        f"<i>{html.escape(HISTORICAL_DISCLAIMER)}</i>"
                    ),
                    dedup_key=row.dedup_key,
                )
                batches.append(([row.id], msg))
            elif row.alert is not None:
                if is_digest and len(claimed_logs) > 1:
                    digest_groups.setdefault(row.recipient, []).append(row)
                else:
                    batches.append(
                        (
                            [row.id],
                            NotificationMessage(
                                recipient=row.recipient,
                                text=format_single_alert_html(row.alert),
                                dedup_key=row.dedup_key,
                            ),
                        )
                    )

        for recipient, group_rows in digest_groups.items():
            alerts = [r.alert for r in group_rows if r.alert is not None]
            if not alerts:
                continue
            batches.append(
                (
                    [r.id for r in group_rows],
                    NotificationMessage(
                        recipient=recipient,
                        text=format_digest_html(alerts),
                        dedup_key=f"digest:{group_rows[0].id}:{len(group_rows)}",
                    ),
                )
            )

    delivered_count = 0

    # Execute network calls OUTSIDE database locks/transactions
    for batch_ids, message in batches:
        send_error: Optional[NotificationError] = None
        ext_id: Optional[str] = None
        try:
            result = provider.send_message(message)
            ext_id = result.external_message_id
        except NotificationError as exc:
            send_error = exc
        except Exception as exc:
            send_error = NotificationError(str(exc), retryable=True)

        attempt_ts = ensure_utc(now_utc) if now_utc is not None else _utc_now()
        with session_factory() as db:
            rows = list(
                db.scalars(select(NotificationLog).where(NotificationLog.id.in_(batch_ids))).all()
            )
            for row in rows:
                row.attempt_count += 1
                row.last_attempt_at = attempt_ts
                row.locked_at = None
                if send_error is None:
                    row.status = NotificationStatus.SENT
                    row.sent_at = attempt_ts
                    row.external_message_id = ext_id
                    row.error_message = None
                    row.next_retry_at = None
                    delivered_count += 1
                else:
                    row.error_message = sanitize_notification_error(str(send_error))
                    if send_error.retryable and row.attempt_count < row.max_attempts:
                        delay_sec = compute_retry_backoff_seconds(
                            row.attempt_count,
                            base_seconds=backoff_base_seconds,
                        )
                        row.status = NotificationStatus.PENDING
                        row.next_retry_at = attempt_ts + timedelta(seconds=delay_sec)
                    else:
                        row.status = NotificationStatus.FAILED
                        row.next_retry_at = None
            db.commit()

    return delivered_count


def send_test_notification(
    *,
    session_factory: sessionmaker[Session],
    provider: NotificationProvider,
    cfg: Settings,
    user: User,
) -> NotificationLog:
    """Create and deliver a single test notification for the connected owner account."""
    chat_id = (user.telegram_chat_id or "").strip()
    if not chat_id:
        raise NotificationError(
            "Link your Telegram account in Settings before sending a test notification.",
            retryable=False,
        )

    with session_factory() as db:
        log_row = NotificationLog(
            store_id=user.store_id,
            alert_id=None,
            event_type="TEST_NOTIFICATION",
            channel=provider.channel,
            recipient=chat_id,
            dedup_key=f"test:{user.id}:{uuid.uuid4().hex}",
            status=NotificationStatus.PENDING,
            attempt_count=0,
            max_attempts=1,
            next_retry_at=_utc_now(),
            payload_preview="KiranaIQ Telegram Connection Test",
        )
        db.add(log_row)
        db.commit()
        db.refresh(log_row)
        created_id = log_row.id

    deliver_pending_notifications(
        session_factory=session_factory,
        provider=provider,
        cfg=cfg,
        log_ids=[created_id],
        ignore_schedule=True,
    )

    with session_factory() as db:
        refreshed = db.scalar(select(NotificationLog).where(NotificationLog.id == created_id))
        assert refreshed is not None
        return refreshed


def process_alerts_and_enqueue_after_posting(
    *,
    session_factory: sessionmaker[Session],
    provider: NotificationProvider,
    cfg: Settings,
    purchase_ids: Sequence[int],
) -> None:
    """Background task run after invoice approval: evaluate alerts, queue & deliver due notifications."""
    if not purchase_ids:
        return
    try:
        with session_factory() as db:
            alerts = evaluate_price_alerts_for_purchases(db, purchase_ids=purchase_ids, cfg=cfg)
            if not alerts:
                return
            alert_ids = [a.id for a in alerts]
            logs = enqueue_notifications_for_alerts(db, alert_ids=alert_ids, cfg=cfg)
            log_ids = [lg.id for lg in logs]

        if log_ids:
            deliver_pending_notifications(
                session_factory=session_factory,
                provider=provider,
                cfg=cfg,
                log_ids=log_ids,
            )
    except Exception as exc:
        logger.warning("Post-approval alert evaluation failed safely: %s", sanitize_notification_error(str(exc)))
