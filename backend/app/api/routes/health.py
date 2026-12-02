"""Service health endpoint with database connectivity probe."""

from __future__ import annotations

import io
import json
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, require_current_user
from app.core.config import Settings
from app.core.metrics import runtime_metrics
from app.models import (
    Invoice,
    InvoiceStatus,
    NotificationLog,
    NotificationStatus,
    SecurityAuditLog,
    User,
)
from app.schemas import HealthResponse
from app.services.audit_log import record_audit_event
from scripts.backup_db import backup_sqlite_database

router = APIRouter(tags=["health"])


def _probe_db(db: Session) -> bool:
    try:
        return db.execute(text("SELECT 1")).scalar() == 1
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> HealthResponse:
    db_ok = _probe_db(db)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=cfg.app_name,
        environment=cfg.app_env,
        database="connected" if db_ok else "error",
        ai_provider=cfg.ai_provider,
        notification_provider=cfg.notification_provider,
        timestamp=datetime.now(timezone.utc),
    )


def _dir_stats(directory: Path) -> tuple[int, int, Optional[str]]:
    if not directory.exists():
        return 0, 0, None
    files = [p for p in directory.iterdir() if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in files)
    latest_iso: Optional[str] = None
    if files:
        latest_mtime = max(p.stat().st_mtime for p in files)
        latest_iso = datetime.fromtimestamp(latest_mtime, tz=timezone.utc).isoformat()
    return len(files), total_bytes, latest_iso


def _store_invoice_storage_stats(
    db: Session,
    _storage_dir: Path,
    store_id: int,
) -> tuple[int, int]:
    """Count and sum uploaded invoice file sizes only for the given store."""
    row = db.execute(
        select(
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.file_size_bytes), 0),
        ).where(Invoice.store_id == store_id)
    ).one()
    return int(row[0] or 0), int(row[1] or 0)


@router.get("/api/v1/system/metrics")
def system_metrics(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> dict[str, object]:
    """Authenticated runtime diagnostics: API latency, worker queues, DB & storage usage."""
    db_ok = _probe_db(db)
    is_admin = _user.role == "ADMIN"
    db_size_bytes = 0
    wal_size_bytes = 0
    if is_admin and cfg.v2_database_url.startswith("sqlite:///") and ":memory:" not in cfg.v2_database_url:
        db_file = Path(cfg.v2_database_url.removeprefix("sqlite:///"))
        if db_file.is_file():
            db_size_bytes = db_file.stat().st_size
        wal_file = Path(f"{db_file}-wal")
        if wal_file.is_file():
            wal_size_bytes = wal_file.stat().st_size

    if is_admin:
        inv_files, inv_bytes, _ = _dir_stats(cfg.storage_path)
        backup_dir = Path("/app/backups") if Path("/app/backups").exists() else cfg.storage_path.parent.parent / "backups"
        bkp_files, bkp_bytes, latest_bkp_at = _dir_stats(backup_dir)
    else:
        if _user.store_id is not None:
            inv_files, inv_bytes = _store_invoice_storage_stats(db, cfg.storage_path, _user.store_id)
        else:
            inv_files, inv_bytes = 0, 0
        bkp_files, bkp_bytes, latest_bkp_at = 0, 0, None

    inv_filter = [Invoice.store_id == _user.store_id] if _user.store_id is not None else []
    nl_filter = [NotificationLog.store_id == _user.store_id] if _user.store_id is not None else []
    queued_invoices = int(
        db.scalar(select(func.count(Invoice.id)).where(Invoice.status == InvoiceStatus.QUEUED, *inv_filter)) or 0
    )
    scanning_invoices = int(
        db.scalar(select(func.count(Invoice.id)).where(Invoice.status == InvoiceStatus.SCANNING, *inv_filter)) or 0
    )
    scan_failed_invoices = int(
        db.scalar(select(func.count(Invoice.id)).where(Invoice.status == InvoiceStatus.SCAN_FAILED, *inv_filter)) or 0
    )
    pending_notifications = int(
        db.scalar(select(func.count(NotificationLog.id)).where(NotificationLog.status == NotificationStatus.PENDING, *nl_filter)) or 0
    )
    sent_notifications = int(
        db.scalar(select(func.count(NotificationLog.id)).where(NotificationLog.status == NotificationStatus.SENT, *nl_filter)) or 0
    )
    failed_notifications = int(
        db.scalar(select(func.count(NotificationLog.id)).where(NotificationLog.status == NotificationStatus.FAILED, *nl_filter)) or 0
    )

    snap = runtime_metrics.snapshot()
    return {
        **snap,
        "environment": cfg.app_env,
        "ai_provider": cfg.ai_provider,
        "notification_provider": cfg.notification_provider,
        "sweep_enabled": cfg.notification_sweep_enabled,
        "database": {
            "connected": db_ok,
            "db_size_bytes": db_size_bytes,
            "wal_size_bytes": wal_size_bytes,
        },
        "storage": {
            "invoice_files_count": inv_files,
            "invoice_storage_bytes": inv_bytes,
            "backup_files_count": bkp_files,
            "backup_storage_bytes": bkp_bytes,
            "latest_backup_at": latest_bkp_at,
        },
        "queues": {
            "queued_invoices": queued_invoices,
            "scanning_invoices": scanning_invoices,
            "scan_failed_invoices": scan_failed_invoices,
            "pending_notifications": pending_notifications,
            "sent_notifications": sent_notifications,
            "failed_notifications": failed_notifications,
        },
    }


@router.get("/api/v1/system/backup/download")
def download_offmachine_backup(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> Response:
    """Create a WAL-safe verified SQLite + invoice vault ZIP archive for off-machine storage (ADMIN only)."""
    if _user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Full system backup download is restricted to workspace administrators.",
        )

    if not cfg.v2_database_url.startswith("sqlite:///") or ":memory:" in cfg.v2_database_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="On-demand SQLite snapshot download is only supported for file-backed SQLite databases.",
        )

    db_file = Path(cfg.v2_database_url.removeprefix("sqlite:///")).resolve()
    if not db_file.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Database file not found.",
        )

    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp_dir:
        snap = backup_sqlite_database(db_file, Path(tmp_dir), keep_last=1)
        inv_files = [p for p in cfg.storage_path.iterdir() if p.is_file()] if cfg.storage_path.is_dir() else []
        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "app": cfg.app_name,
            "environment": cfg.app_env,
            "db_integrity": "ok",
            "invoice_files_count": len(inv_files),
        }
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(snap, arcname="kiranaiq_v2_snapshot.db")
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            for f in inv_files:
                zf.write(f, arcname=f"invoices/{f.name}")

    record_audit_event(
        db,
        event_type="backup_downloaded",
        user_id=_user.id,
        store_id=_user.store_id,
        request=request,
        details={"invoice_files_count": len(inv_files)},
        commit=True,
    )
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="kiranaiq_v2_backup_{ts}.zip"'
        },
    )


@router.get("/ready", response_model=HealthResponse)
def readiness_check(
    response: Response,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> HealthResponse:
    db_ok = _probe_db(db)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=cfg.app_name,
        environment=cfg.app_env,
        database="connected" if db_ok else "error",
        ai_provider=cfg.ai_provider,
        notification_provider=cfg.notification_provider,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/api/v1/system/audit-logs")
def list_security_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> dict[str, object]:
    """List recent security audit events scoped to the active store (or all stores for ADMIN)."""
    stmt = select(SecurityAuditLog).order_by(SecurityAuditLog.id.desc()).limit(limit)
    if _user.role != "ADMIN":
        if _user.store_id is not None:
            stmt = stmt.where(SecurityAuditLog.store_id == _user.store_id)
        else:
            stmt = stmt.where(SecurityAuditLog.user_id == _user.id)
    rows = db.scalars(stmt).all()
    return {
        "items": [
            {
                "id": r.id,
                "store_id": r.store_id,
                "user_id": r.user_id,
                "event_type": r.event_type,
                "ip_address": r.ip_address,
                "detail_json": r.detail_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
