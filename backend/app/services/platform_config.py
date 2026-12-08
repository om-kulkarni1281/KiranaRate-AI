"""Platform-level operational configuration managed safely by Super Admin."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models import PlatformSetting

_LOCK = threading.Lock()
_CACHE: Dict[str, Any] = {}
_CACHE_EXPIRES_AT = 0.0
_CACHE_TTL_SECONDS = 5.0

DEFAULT_FEATURE_FLAGS: Dict[str, bool] = {
    "telegram_intake_enabled": True,
    "price_intelligence_enabled": True,
    "gst_export_enabled": True,
    "tally_export_enabled": True,
    "ai_sku_suggestions_enabled": True,
}


def invalidate_platform_config_cache() -> None:
    global _CACHE_EXPIRES_AT
    with _LOCK:
        _CACHE.clear()
        _CACHE_EXPIRES_AT = 0.0


def _read_raw_settings_map(db: Session) -> Dict[str, str]:
    try:
        rows = db.scalars(select(PlatformSetting)).all()
        return {row.key: row.value_json for row in rows}
    except Exception:
        # Table may not exist prior to alembic upgrade in isolated unit tests
        return {}


def get_platform_config(db: Session, cfg: Settings) -> Dict[str, Any]:
    raw = _read_raw_settings_map(db)

    def _bool(key: str, default: bool) -> bool:
        if key not in raw:
            return default
        try:
            return bool(json.loads(raw[key]))
        except Exception:
            return default

    def _int(key: str, default: int, lo: int, hi: int) -> int:
        if key not in raw:
            return default
        try:
            val = int(json.loads(raw[key]))
            return max(lo, min(hi, val))
        except Exception:
            return default

    def _float(key: str, default: float, lo: float, hi: float) -> float:
        if key not in raw:
            return default
        try:
            val = float(json.loads(raw[key]))
            return max(lo, min(hi, val))
        except Exception:
            return default

    def _str(key: str, default: str, max_len: int = 240) -> str:
        if key not in raw:
            return default
        try:
            val = json.loads(raw[key])
            return str(val).strip()[:max_len] if val is not None else default
        except Exception:
            return default

    flags = dict(DEFAULT_FEATURE_FLAGS)
    if "feature_flags" in raw:
        try:
            parsed_flags = json.loads(raw["feature_flags"])
            if isinstance(parsed_flags, dict):
                for k in DEFAULT_FEATURE_FLAGS:
                    if k in parsed_flags:
                        flags[k] = bool(parsed_flags[k])
        except Exception:
            pass

    return {
        "maintenance_mode": _bool("maintenance_mode", False),
        "maintenance_message": _str(
            "maintenance_message",
            "KiranaIQ is undergoing scheduled platform maintenance. Please try again shortly.",
        ),
        "maintenance_eta": _str("maintenance_eta", "", max_len=80),
        "allow_self_registration": _bool("allow_self_registration", cfg.allow_self_registration),
        "max_upload_size_mb": _int("max_upload_size_mb", cfg.max_upload_size_mb, 1, 20),
        "default_alert_min_gap_pct": _float("default_alert_min_gap_pct", cfg.price_alert_min_gap_pct, 0.5, 50.0),
        "observability_api_error_rate_pct": _float("observability_api_error_rate_pct", 5.0, 0.5, 50.0),
        "observability_gemini_failure_threshold": _int("observability_gemini_failure_threshold", 3, 1, 100),
        "observability_telegram_stale_minutes": _int("observability_telegram_stale_minutes", 15, 2, 1440),
        "feature_flags": flags,
    }


def update_platform_config(
    db: Session,
    cfg: Settings,
    *,
    updates: Dict[str, Any],
    updated_by: int,
) -> Dict[str, Any]:
    allowed_keys = {
        "maintenance_mode",
        "maintenance_message",
        "maintenance_eta",
        "allow_self_registration",
        "max_upload_size_mb",
        "default_alert_min_gap_pct",
        "observability_api_error_rate_pct",
        "observability_gemini_failure_threshold",
        "observability_telegram_stale_minutes",
        "feature_flags",
    }
    for key, val in updates.items():
        if key not in allowed_keys or val is None:
            continue
        if key == "feature_flags" and isinstance(val, dict):
            current = get_platform_config(db, cfg)["feature_flags"]
            merged = {k: bool(val.get(k, current[k])) for k in DEFAULT_FEATURE_FLAGS}
            serialized = json.dumps(merged)
        else:
            serialized = json.dumps(val)
        row = db.scalar(select(PlatformSetting).where(PlatformSetting.key == key))
        if row is None:
            row = PlatformSetting(key=key, value_json=serialized, updated_by=updated_by)
            db.add(row)
        else:
            row.value_json = serialized
            row.updated_by = updated_by
    db.flush()
    invalidate_platform_config_cache()
    return get_platform_config(db, cfg)


def is_maintenance_mode_active(session_factory: sessionmaker[Session]) -> tuple[bool, str]:
    global _CACHE_EXPIRES_AT
    now = time.monotonic()
    with _LOCK:
        if now < _CACHE_EXPIRES_AT and "maintenance_mode" in _CACHE:
            return bool(_CACHE["maintenance_mode"]), str(_CACHE.get("maintenance_message", ""))

    mode = False
    msg = "KiranaIQ is undergoing scheduled platform maintenance. Please try again shortly."
    eta = ""
    try:
        with session_factory() as db:
            raw = _read_raw_settings_map(db)
            if "maintenance_mode" in raw:
                mode = bool(json.loads(raw["maintenance_mode"]))
            if "maintenance_message" in raw:
                msg = str(json.loads(raw["maintenance_message"]) or msg)[:240]
            if "maintenance_eta" in raw:
                eta = str(json.loads(raw["maintenance_eta"]) or "").strip()[:80]
    except Exception:
        mode = False
    if eta:
        msg = f"{msg} (ETA: {eta})"

    with _LOCK:
        _CACHE["maintenance_mode"] = mode
        _CACHE["maintenance_message"] = msg
        _CACHE_EXPIRES_AT = now + _CACHE_TTL_SECONDS
    return mode, msg
