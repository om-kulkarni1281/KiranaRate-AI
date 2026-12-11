"""Telegram account linking, webhook verification, and owner notification preferences."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import (
    NotificationFrequency,
    NotificationPreference,
    SecurityAuditLog,
    Store,
    TelegramLinkToken,
    User,
)
from app.services.audit_log import record_audit_event


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive/aware datetimes cleanly into UTC-aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_link_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def mask_chat_id(chat_id: Optional[str]) -> Optional[str]:
    if not chat_id:
        return None
    txt = chat_id.strip()
    if len(txt) <= 4:
        return "*" * len(txt)
    return f"{'*' * (len(txt) - 4)}{txt[-4:]}"


def parse_categories_json(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(v).strip() for v in parsed if str(v).strip()]
    except ValueError:
        pass
    return []


def get_or_create_preferences(
    db: Session,
    *,
    user_id: int,
    cfg: Settings,
) -> NotificationPreference:
    pref = db.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    if pref is None:
        pref = NotificationPreference(
            user_id=user_id,
            telegram_enabled=True,
            min_price_diff_pct=Decimal(str(cfg.price_alert_min_gap_pct)),
            min_price_diff_paise=int(cfg.price_alert_min_gap_paise),
            frequency=NotificationFrequency.IMMEDIATE.value,
            preferred_categories_json=json.dumps([]),
            quiet_hours_enabled=False,
            quiet_hours_start="22:00",
            quiet_hours_end="07:00",
            timezone_name="Asia/Kolkata",
            max_alerts_per_day=10,
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def get_active_owner_and_preference(
    db: Session,
    cfg: Settings,
    *,
    store_id: Optional[int] = None,
) -> Optional[Tuple[User, NotificationPreference]]:
    """Return the active store owner account and ensure default preferences exist."""
    stmt = select(User).where(User.is_active.is_(True))
    if store_id is not None:
        stmt = stmt.where(User.store_id == store_id).order_by(
            (User.role == "SUPER_ADMIN").asc(),
            User.id.asc(),
        )
    else:
        stmt = stmt.where(User.role != "SUPER_ADMIN").order_by(User.id.asc())
    user = db.scalar(stmt)
    if user is None:
        return None
    pref = get_or_create_preferences(db, user_id=user.id, cfg=cfg)
    return user, pref


def issue_telegram_link_token(
    db: Session,
    *,
    user_id: int,
    ttl_minutes: int = 15,
) -> Tuple[str, datetime]:
    """Generate a cryptographic single-use verification token and revoke older active ones."""
    now = _utc_now()
    expires_at = now + timedelta(minutes=max(1, ttl_minutes))

    # Invalidate older unconsumed tokens for this user
    db.execute(
        update(TelegramLinkToken)
        .where(
            TelegramLinkToken.user_id == user_id,
            TelegramLinkToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    raw_token = f"KRIQ_{secrets.token_urlsafe(18)}"
    record = TelegramLinkToken(
        user_id=user_id,
        token_hash=hash_link_token(raw_token),
        expires_at=expires_at,
    )
    db.add(record)
    db.commit()
    return raw_token, expires_at


def verify_telegram_webhook_secret(
    *,
    expected_secret: str,
    header_secret: Optional[str],
) -> bool:
    """Fail-closed constant-time verification for Telegram webhook header."""
    expected = (expected_secret or "").strip()
    provided = (header_secret or "").strip()
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected, provided)


def extract_link_token_from_text(text: str) -> Optional[str]:
    """Parse '/start KRIQ_...' or '/link KRIQ_...' from a Telegram message."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    parts = cleaned.split()
    if parts[0].lower().startswith("/start") or parts[0].lower().startswith("/link"):
        if len(parts) >= 2:
            candidate = parts[1].strip()
            return candidate if candidate.startswith("KRIQ_") else None
        return None
    if parts[0].startswith("KRIQ_"):
        return parts[0]
    return None


def consume_telegram_link_token(
    db: Session,
    *,
    raw_token: str,
    chat_id: str,
    username: Optional[str] = None,
) -> Tuple[bool, str, Optional[User]]:
    """Atomically verify, consume, and link an owner Telegram chat ID."""
    cleaned_token = (raw_token or "").strip()
    cleaned_chat = (chat_id or "").strip()
    if not cleaned_token or not cleaned_chat:
        return False, "Missing verification token or chat identifier.", None

    token_hash = hash_link_token(cleaned_token)
    now = _utc_now()
    record = db.scalar(
        select(TelegramLinkToken).where(TelegramLinkToken.token_hash == token_hash)
    )
    if record is None:
        return False, "Invalid verification token.", None
    if record.used_at is not None:
        return False, "Verification token has already been used.", None
    if ensure_utc(record.expires_at) <= now:
        return False, "Verification token has expired. Generate a new one in Settings.", None

    # Atomic single-use claim so concurrent replays cannot consume twice
    claim_res = db.execute(
        update(TelegramLinkToken)
        .where(
            TelegramLinkToken.id == record.id,
            TelegramLinkToken.used_at.is_(None),
        )
        .values(
            used_at=now,
            linked_chat_id=cleaned_chat,
            linked_username=username.strip()[:128] if username else None,
        )
    )
    if (claim_res.rowcount or 0) != 1:
        db.rollback()
        return False, "Verification token has already been used.", None

    user = db.scalar(select(User).where(User.id == record.user_id, User.is_active.is_(True)))
    if user is None:
        db.rollback()
        return False, "Associated owner account is inactive or missing.", None

    if (user.role or "").upper() == "SUPER_ADMIN":
        db.rollback()
        record_audit_event(
            db,
            event_type="telegram_link_failed",
            user_id=user.id,
            store_id=user.store_id,
            details={"reason": "super_admin_not_eligible"},
        )
        db.commit()
        return (
            False,
            "Super Admin accounts cannot be linked for store invoice intake. Connect a Store Owner account instead.",
            None,
        )

    if user.store_id is not None:
        store = db.scalar(select(Store).where(Store.id == user.store_id))
        if store is not None and not getattr(store, "telegram_enabled", True):
            db.rollback()
            record_audit_event(
                db,
                event_type="telegram_link_failed",
                user_id=user.id,
                store_id=user.store_id,
                details={"reason": "store_telegram_disabled"},
            )
            db.commit()
            return False, "Telegram integration is disabled for this store.", None

    conflict_user = db.scalar(
        select(User).where(
            User.telegram_chat_id == cleaned_chat,
            User.id != user.id,
            User.is_active.is_(True),
        )
    )
    if conflict_user is not None:
        db.rollback()
        record_audit_event(
            db,
            event_type="telegram_link_failed",
            user_id=user.id,
            store_id=user.store_id,
            details={
                "reason": "telegram_chat_already_linked",
                "chat_masked": mask_chat_id(cleaned_chat),
            },
        )
        db.commit()
        return (
            False,
            "This Telegram account is already linked to another KiranaIQ store. Disconnect it from that account first.",
            None,
        )

    user.telegram_chat_id = cleaned_chat
    user.telegram_username = username.strip()[:128] if username else None
    user.telegram_linked_at = now
    record_audit_event(
        db,
        event_type="telegram_linked",
        user_id=user.id,
        store_id=user.store_id,
        details={"chat_masked": mask_chat_id(cleaned_chat)},
    )
    db.commit()
    db.refresh(user)
    return True, "Telegram account linked successfully.", user


def poll_telegram_linking_updates_once(
    db: Session,
    *,
    provider: object,
) -> int:
    """Poll Telegram getUpdates via provider.fetch_recent_start_updates() and link valid /start tokens."""
    fetch_fn = getattr(provider, "fetch_recent_start_updates", None)
    if not callable(fetch_fn):
        return 0
    updates = fetch_fn()
    linked_count = 0
    for evt in updates:
        token = extract_link_token_from_text(getattr(evt, "text", ""))
        if not token:
            continue
        ok, _, linked_user = consume_telegram_link_token(
            db,
            raw_token=token,
            chat_id=evt.chat_id,
            username=evt.username,
        )
        if ok and linked_user is not None:
            linked_count += 1
    return linked_count


def process_telegram_updates_once(
    db: Session,
    *,
    provider: object,
    session_factory: sessionmaker[Session],
    storage_dir: Path,
    extractor: object,
    max_upload_bytes: int = 10 * 1024 * 1024,
) -> tuple[int, int]:
    """
    Poll Telegram updates for both `/start <token>` account linking and
    bill-by-photo / PDF document ingestion for already-linked store accounts.
    Returns `(linked_count, ingested_count)`.
    """
    from app.models import Invoice, InvoiceStatus
    from app.providers.notifications.base import NotificationMessage
    from app.services.invoice_intake import ingest_invoice_bytes
    from app.services.scan_worker import scan_invoice_by_id

    fetch_fn = getattr(provider, "fetch_recent_start_updates", None)
    if not callable(fetch_fn):
        return 0, 0
    updates = fetch_fn()
    linked_count = 0
    ingested_count = 0
    download_fn = getattr(provider, "download_file_bytes", None)
    send_fn = getattr(provider, "send_message", None)
    logger = logging.getLogger(__name__)

    def _safe_reply(chat_id: str, text: str, dedup_key: str) -> None:
        if not callable(send_fn):
            return
        try:
            send_fn(
                NotificationMessage(
                    recipient=chat_id,
                    text=text,
                    dedup_key=dedup_key,
                )
            )
        except Exception as exc:
            logger.warning("Telegram reply failed: %s", exc)

    for evt in updates:
        chat_id = str(evt.chat_id)
        text_raw = (getattr(evt, "text", "") or "").strip()
        token = extract_link_token_from_text(text_raw)
        if token:
            ok, msg, linked_user = consume_telegram_link_token(
                db,
                raw_token=token,
                chat_id=chat_id,
                username=evt.username,
            )
            if ok and linked_user is not None:
                linked_count += 1
                _safe_reply(
                    chat_id,
                    "<b>KiranaIQ Linked!</b>\nYour Telegram account is now connected for procurement alerts and bill-by-photo.",
                    f"tg_link_ok:{evt.update_id}",
                )
            else:
                _safe_reply(
                    chat_id,
                    f"Linking failed: {msg} Please generate a fresh link in Settings.",
                    f"tg_link_err:{evt.update_id}",
                )
            continue

        linked_user = db.scalar(
            select(User).where(
                User.telegram_chat_id == chat_id,
                User.is_active.is_(True),
            )
        )

        file_id = getattr(evt, "photo_file_id", None) or getattr(evt, "document_file_id", None)
        if file_id and callable(download_fn):
            if linked_user is None:
                _safe_reply(
                    chat_id,
                    "Please link your KiranaIQ store account in <b>Settings → Telegram Alerts</b> before sending bills.",
                    f"tg_unlinked:{evt.update_id}",
                )
                continue

            if linked_user.store_id is not None:
                store_obj = db.scalar(select(Store).where(Store.id == linked_user.store_id))
                if store_obj is not None and not getattr(store_obj, "telegram_enabled", True):
                    _safe_reply(
                        chat_id,
                        "Telegram integration is currently disabled for your store. Contact platform support or check Settings.",
                        f"tg_disabled:{evt.update_id}",
                    )
                    continue

            source_ref = f"tg:{chat_id}:{evt.update_id}"
            already_ingested = db.scalar(
                select(Invoice.id).where(
                    Invoice.store_id == linked_user.store_id,
                    Invoice.source_ref == source_ref,
                )
            )
            if already_ingested is not None:
                continue

            try:
                raw_bytes, mime_type = download_fn(
                    file_id,
                    max_bytes=max_upload_bytes,
                    fallback_mime_type=getattr(evt, "document_mime_type", None),
                )
                inv = ingest_invoice_bytes(
                    db,
                    storage_dir=storage_dir,
                    raw_bytes=raw_bytes,
                    mime_type=mime_type,
                    source="TELEGRAM",
                    source_ref=source_ref,
                    store_id=linked_user.store_id,
                )
            except HTTPException as exc:
                _safe_reply(chat_id, f"Bill skipped: {exc.detail}", f"tg_skip:{evt.update_id}")
                continue
            except Exception as exc:
                logger.warning("Telegram bill photo intake failed: %s", exc)
                _safe_reply(
                    chat_id,
                    "Could not process that bill file. Please send a clear JPG, PNG, WEBP, or PDF under the size limit.",
                    f"tg_dl_err:{evt.update_id}",
                )
                continue

            final_status = scan_invoice_by_id(
                session_factory=session_factory,
                storage_dir=storage_dir,
                extractor=extractor,  # type: ignore[arg-type]
                invoice_id=inv.id,
            )
            ingested_count += 1
            if final_status == InvoiceStatus.SCAN_FAILED:
                _safe_reply(
                    chat_id,
                    (
                        f"<b>Bill Received:</b> {inv.invoice_uid}\n"
                        "Status: <code>SCAN_FAILED</code>\n"
                        "AI extraction failed. Open KiranaIQ Invoices to retry or enter manually."
                    ),
                    f"tg_bill_fail:{inv.id}",
                )
            else:
                _safe_reply(
                    chat_id,
                    (
                        f"<b>Bill Received:</b> {inv.invoice_uid}\n"
                        f"Status: <code>{final_status.value}</code>\n"
                        "Open KiranaIQ <b>Needs Review</b> to verify and approve."
                    ),
                    f"tg_bill_ack:{inv.id}",
                )
            continue

        if getattr(evt, "has_unsupported_attachment", False):
            _safe_reply(
                chat_id,
                "Unsupported file type. Please send a JPG, PNG, WEBP photo or PDF invoice.",
                f"tg_unsupported:{evt.update_id}",
            )
            continue

        if text_raw:
            cmd = text_raw.split()[0].lower()
            if cmd.startswith("/start"):
                if linked_user is not None:
                    _safe_reply(
                        chat_id,
                        "<b>KiranaIQ AI is connected!</b>\nSend a clear bill photo or PDF invoice anytime to scan it into <b>Needs Review</b>.",
                        f"tg_start:{evt.update_id}",
                    )
                else:
                    _safe_reply(
                        chat_id,
                        "<b>Welcome to KiranaIQ AI!</b>\nOpen <b>Settings → Telegram Alerts</b> in KiranaIQ, click <b>Link Telegram</b>, and tap Start to connect your store.",
                        f"tg_start:{evt.update_id}",
                    )
            else:
                if linked_user is not None:
                    _safe_reply(
                        chat_id,
                        "Send a bill photo or PDF invoice and I will scan it into your store's <b>Needs Review</b> queue.",
                        f"tg_help:{evt.update_id}",
                    )
                else:
                    _safe_reply(
                        chat_id,
                        "Your Telegram chat is not linked to a KiranaIQ store yet. Open <b>Settings → Telegram Alerts</b> in KiranaIQ to link your account.",
                        f"tg_help:{evt.update_id}",
                    )

    return linked_count, ingested_count


def unlink_telegram_account(db: Session, *, user: User) -> User:
    user.telegram_chat_id = None
    user.telegram_username = None
    user.telegram_linked_at = None
    db.commit()
    db.refresh(user)
    return user


def get_telegram_onboarding_state(db: Session, *, user: User) -> Tuple[bool, bool]:
    """
    Return `(show_telegram_onboarding_modal, telegram_onboarding_deferred)` backed by
    `AuditEvent` + `User.telegram_chat_id` (no schema migration required).

    - Super Admin, Staff, Admin (initial setup), and already-linked users never see the modal.
    - Users who clicked "Do This Later" (`telegram_onboarding_deferred`) never see the modal again.
    - Existing users with > 1 `login_success` or without `store_registered` never see the modal.
    - Newly registered Store Owners on their very first login (until linked or deferred) see it.
    """
    if (user.role or "").upper() != "STORE_OWNER":
        return False, False
    if (user.telegram_chat_id or "").strip():
        return False, False

    is_deferred = (
        db.scalar(
            select(SecurityAuditLog.id).where(
                SecurityAuditLog.user_id == user.id,
                SecurityAuditLog.event_type == "telegram_onboarding_deferred",
            )
        )
        is not None
    )
    if is_deferred:
        return False, True

    has_registered = (
        db.scalar(
            select(SecurityAuditLog.id).where(
                SecurityAuditLog.user_id == user.id,
                SecurityAuditLog.event_type == "store_registered",
            )
        )
        is not None
    )
    if not has_registered:
        return False, False

    login_count = int(
        db.scalar(
            select(func.count(SecurityAuditLog.id)).where(
                SecurityAuditLog.user_id == user.id,
                SecurityAuditLog.event_type == "login_success",
            )
        )
        or 0
    )
    return (login_count == 1), False


def defer_telegram_onboarding(db: Session, *, user: User) -> None:
    """Persist 'Do This Later' in security_audit_logs so the first-login modal does not reappear."""
    existing = db.scalar(
        select(SecurityAuditLog.id).where(
            SecurityAuditLog.user_id == user.id,
            SecurityAuditLog.event_type == "telegram_onboarding_deferred",
        )
    )
    if existing is None:
        record_audit_event(
            db,
            event_type="telegram_onboarding_deferred",
            user_id=user.id,
            store_id=user.store_id,
            details={"action": "do_this_later"},
        )
        db.commit()
