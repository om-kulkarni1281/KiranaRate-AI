"""Secure OTP-based password reset service with anti-enumeration and session invalidation."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    enforce_rate_limit,
    hash_password,
    validate_email_format,
    validate_password_strength,
)
from app.models import PasswordResetOtp, User
from app.services.audit_log import record_audit_event
from app.services.email_service import (
    EmailConfigurationError,
    EmailDeliveryError,
    EmailProvider,
)

logger = logging.getLogger(__name__)

RESET_PURPOSE = "password_reset"
GENERIC_FORGOT_PASSWORD_MESSAGE = (
    "If an account with that email exists, a 6-digit verification code has been sent."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hash_otp(*, user_id: int, purpose: str, otp_code: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    payload = f"{user_id}:{purpose}:{otp_code}".encode("utf-8")
    digest = hmac.new(bytes.fromhex(salt_hex), payload, hashlib.sha256).hexdigest()
    return f"{salt_hex}${digest}"


def _verify_otp_hash(*, user_id: int, purpose: str, otp_code: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    candidate = _hash_otp(user_id=user_id, purpose=purpose, otp_code=otp_code, salt=salt_hex)
    return hmac.compare_digest(candidate, f"{salt_hex}${expected_digest}")


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalize_otp(raw_otp: str) -> str:
    clean = (raw_otp or "").strip()
    if len(clean) != 6 or not clean.isdigit():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Enter the 6-digit verification code sent to your email.",
        )
    return clean


def _normalize_email_or_422(raw_email: str) -> str:
    clean = (raw_email or "").strip().lower()
    ok, err = validate_email_format(clean)
    if not ok:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=err)
    return clean


def _enforce_email_rate_limit(
    request: Request,
    *,
    scope: str,
    email: str,
    cfg: Settings,
) -> None:
    email_digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:16]
    enforce_rate_limit(
        request,
        scope=f"{scope}_ip",
        max_requests=cfg.rate_limit_auth_per_minute,
        enabled=cfg.rate_limit_enabled,
    )
    enforce_rate_limit(
        request,
        scope=f"{scope}_acct_{email_digest}",
        max_requests=max(5, min(cfg.rate_limit_auth_per_minute, 10)),
        enabled=cfg.rate_limit_enabled,
    )


def request_password_reset_otp(
    *,
    db: Session,
    cfg: Settings,
    email_provider: EmailProvider,
    raw_email: str,
    request: Request,
) -> int:
    """Create and email a single-use 6-digit OTP without revealing whether the email exists."""
    email = _normalize_email_or_422(raw_email)
    email_hash = hashlib.sha256(email.encode("utf-8")).hexdigest()[:12]
    _enforce_email_rate_limit(request, scope="auth_forgot_password", email=email, cfg=cfg)

    if not email_provider.is_configured():
        summary_fn = getattr(email_provider, "diagnostic_summary", None)
        diag = summary_fn() if callable(summary_fn) else {"configured": False}
        logger.error("Forgot-password stage=config_missing email_hash=%s diag=%s", email_hash, diag)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset email delivery is not configured. Contact your administrator.",
        )

    logger.info("Forgot-password stage=config_ok email_hash=%s", email_hash)
    cooldown_seconds = max(15, int(cfg.password_reset_resend_cooldown_seconds))
    ttl_minutes = max(5, int(cfg.password_reset_otp_ttl_minutes))
    now = _utc_now()

    user = db.scalar(
        select(User).where(
            func.lower(func.trim(User.email)) == email,
            User.is_active.is_(True),
        )
    )
    if user is None:
        logger.info(
            "Forgot-password stage=user_lookup result=not_found_or_inactive email_hash=%s",
            email_hash,
        )
        return cooldown_seconds

    logger.info(
        "Forgot-password stage=user_lookup result=found user_id=%s email_hash=%s",
        user.id,
        email_hash,
    )

    latest = db.scalar(
        select(PasswordResetOtp)
        .where(
            PasswordResetOtp.user_id == user.id,
            PasswordResetOtp.purpose == RESET_PURPOSE,
            PasswordResetOtp.consumed_at.is_(None),
            PasswordResetOtp.expires_at > now,
        )
        .order_by(PasswordResetOtp.created_at.desc(), PasswordResetOtp.id.desc())
        .limit(1)
    )
    if latest is not None:
        elapsed = (now - _as_utc(latest.created_at)).total_seconds()
        if elapsed < cooldown_seconds:
            remaining = max(1, int(cooldown_seconds - elapsed))
            logger.info(
                "Forgot-password stage=cooldown_suppressed user_id=%s remaining_s=%s",
                user.id,
                remaining,
            )
            # Enforce cooldown silently so unknown vs registered emails remain indistinguishable
            return remaining

    # Invalidate any earlier active OTPs for this user and purpose
    db.execute(
        update(PasswordResetOtp)
        .where(
            PasswordResetOtp.user_id == user.id,
            PasswordResetOtp.purpose == RESET_PURPOSE,
            PasswordResetOtp.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    otp_record = PasswordResetOtp(
        user_id=user.id,
        otp_hash=_hash_otp(user_id=user.id, purpose=RESET_PURPOSE, otp_code=otp_code),
        purpose=RESET_PURPOSE,
        expires_at=now + timedelta(minutes=ttl_minutes),
        attempts=0,
        created_at=now,
    )
    db.add(otp_record)
    record_audit_event(
        db,
        event_type="password_reset_requested",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
    )
    db.commit()
    db.refresh(otp_record)

    try:
        email_provider.send_password_reset_otp(
            to_email=user.email,
            recipient_name=user.owner_name or user.username,
            otp_code=otp_code,
            ttl_minutes=ttl_minutes,
        )
    except EmailConfigurationError as exc:
        otp_record.consumed_at = _utc_now()
        db.commit()
        logger.error("Forgot-password stage=email_config_error user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset email delivery is not configured. Contact your administrator.",
        ) from exc
    except EmailDeliveryError as exc:
        otp_record.consumed_at = _utc_now()
        db.commit()
        logger.error("Forgot-password stage=email_delivery_error user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to send verification email right now. Please try again later.",
        ) from exc

    logger.info("Forgot-password stage=email_dispatched user_id=%s", user.id)
    return cooldown_seconds


def verify_password_reset_otp(
    *,
    db: Session,
    cfg: Settings,
    raw_email: str,
    raw_otp: str,
    request: Request,
) -> str:
    """Verify the 6-digit OTP and issue a short-lived single-use reset token bound to that OTP."""
    email = _normalize_email_or_422(raw_email)
    otp_code = _normalize_otp(raw_otp)
    _enforce_email_rate_limit(request, scope="auth_verify_reset_otp", email=email, cfg=cfg)

    now = _utc_now()
    max_attempts = max(1, int(cfg.password_reset_max_attempts))

    user = db.scalar(
        select(User).where(User.email == email, User.is_active.is_(True))
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    otp_record = db.scalar(
        select(PasswordResetOtp)
        .where(
            PasswordResetOtp.user_id == user.id,
            PasswordResetOtp.purpose == RESET_PURPOSE,
            PasswordResetOtp.consumed_at.is_(None),
        )
        .order_by(PasswordResetOtp.created_at.desc(), PasswordResetOtp.id.desc())
        .limit(1)
    )
    if otp_record is None or _as_utc(otp_record.expires_at) <= now:
        if otp_record is not None and otp_record.consumed_at is None:
            otp_record.consumed_at = now
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    if int(otp_record.attempts) >= max_attempts:
        otp_record.consumed_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many incorrect verification attempts. Please request a new code.",
        )

    if not _verify_otp_hash(
        user_id=user.id,
        purpose=RESET_PURPOSE,
        otp_code=otp_code,
        stored_hash=otp_record.otp_hash,
    ):
        otp_record.attempts = int(otp_record.attempts) + 1
        if int(otp_record.attempts) >= max_attempts:
            otp_record.consumed_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect verification attempts. Please request a new code.",
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    reset_token = secrets.token_urlsafe(32)
    otp_record.reset_token_hash = _hash_reset_token(reset_token)
    record_audit_event(
        db,
        event_type="password_reset_otp_verified",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
    )
    db.commit()
    return reset_token


def complete_password_reset(
    *,
    db: Session,
    cfg: Settings,
    raw_email: str,
    reset_token: Optional[str],
    otp: Optional[str],
    new_password: str,
    confirm_password: str,
    request: Request,
) -> None:
    """Consume the verified OTP/reset token atomically, replace password hash, and revoke sessions."""
    email = _normalize_email_or_422(raw_email)
    _enforce_email_rate_limit(request, scope="auth_reset_password", email=email, cfg=cfg)

    if new_password != confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Passwords do not match.",
        )
    ok_pw, msg_pw = validate_password_strength(new_password)
    if not ok_pw:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=msg_pw)

    clean_token = (reset_token or "").strip()
    clean_otp = (otp or "").strip()
    if not clean_token and not clean_otp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code or reset token is required.",
        )

    now = _utc_now()
    max_attempts = max(1, int(cfg.password_reset_max_attempts))

    user = db.scalar(
        select(User).where(User.email == email, User.is_active.is_(True))
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    otp_record = db.scalar(
        select(PasswordResetOtp)
        .where(
            PasswordResetOtp.user_id == user.id,
            PasswordResetOtp.purpose == RESET_PURPOSE,
            PasswordResetOtp.consumed_at.is_(None),
        )
        .order_by(PasswordResetOtp.created_at.desc(), PasswordResetOtp.id.desc())
        .limit(1)
    )
    if otp_record is None or _as_utc(otp_record.expires_at) <= now:
        if otp_record is not None and otp_record.consumed_at is None:
            otp_record.consumed_at = now
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    if int(otp_record.attempts) >= max_attempts:
        otp_record.consumed_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many incorrect verification attempts. Please request a new code.",
        )

    authorized = False
    if clean_token and otp_record.reset_token_hash:
        authorized = hmac.compare_digest(
            _hash_reset_token(clean_token),
            otp_record.reset_token_hash,
        )
    elif clean_otp and len(clean_otp) == 6 and clean_otp.isdigit():
        authorized = _verify_otp_hash(
            user_id=user.id,
            purpose=RESET_PURPOSE,
            otp_code=clean_otp,
            stored_hash=otp_record.otp_hash,
        )

    if not authorized:
        otp_record.attempts = int(otp_record.attempts) + 1
        if int(otp_record.attempts) >= max_attempts:
            otp_record.consumed_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect verification attempts. Please request a new code.",
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    # Atomic consumption + password replacement + session_version invalidation
    otp_record.consumed_at = now
    otp_record.reset_token_hash = None
    user.password_hash = hash_password(new_password)
    user.session_version = int(user.session_version) + 1
    db.add(otp_record)
    db.add(user)
    record_audit_event(
        db,
        event_type="password_reset_completed",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
    )
    db.commit()
