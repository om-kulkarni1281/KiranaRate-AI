"""Append-only security audit logging service."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import SecurityAuditLog

logger = logging.getLogger(__name__)

_SENSITIVE_KEYS = ("password", "token", "secret", "api_key", "key")


def _extract_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return None


def _sanitize_details(details: Optional[Dict[str, Any]]) -> Optional[str]:
    if not details:
        return None
    cleaned: Dict[str, Any] = {}
    for k, v in details.items():
        if any(s in str(k).lower() for s in _SENSITIVE_KEYS):
            cleaned[k] = "[redacted]"
        else:
            cleaned[k] = v
    return json.dumps(cleaned, default=str)[:2000]


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    user_id: Optional[int] = None,
    store_id: Optional[int] = None,
    request: Optional[Request] = None,
    details: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> None:
    """Record a security-sensitive event without exposing secrets or breaking caller flows."""
    try:
        row = SecurityAuditLog(
            store_id=store_id,
            user_id=user_id,
            event_type=event_type[:64],
            ip_address=_extract_ip(request),
            detail_json=_sanitize_details(details),
        )
        db.add(row)
        if commit:
            db.commit()
    except Exception as exc:
        logger.warning("Failed to persist security audit event %s: %s", event_type, exc)
