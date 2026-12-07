"""Backup integrity, offsite sync status, and manual backup trigger service."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import Settings
from scripts.backup_db import (
    _record_worker_status,
    _verify_sqlite_integrity,
    backup_sqlite_database,
    mirror_backup_file,
    verify_backup_manifest,
    verify_backup_restore,
)


def _resolve_backup_dirs(cfg: Settings) -> tuple[Path, Path]:
    use_container_dirs = cfg.app_env != "test" and str(cfg.storage_path).startswith("/app/")
    backup_dir = (
        Path("/app/backups")
        if use_container_dirs and Path("/app/backups").exists()
        else cfg.storage_path.parent.parent / "backups"
    )
    offsite_dir = (
        Path("/app/offsite_backups")
        if use_container_dirs and Path("/app/offsite_backups").exists()
        else cfg.storage_path.parent.parent / "backups_offsite"
    )
    return backup_dir, offsite_dir


def _dir_usage(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    files = [p for p in path.iterdir() if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def _get_backup_passphrase() -> Optional[str]:
    return (
        os.getenv("KIRANAIQ_BACKUP_PASSPHRASE", "").strip()
        or os.getenv("KIRANAIQ_BACKUP_ENCRYPTION_KEY", "").strip()
        or None
    )


def _read_json_file(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def get_backup_intelligence(cfg: Settings) -> Dict[str, Any]:
    backup_dir, offsite_dir = _resolve_backup_dirs(cfg)
    storage_files, storage_bytes = _dir_usage(cfg.storage_path)
    passphrase = _get_backup_passphrase()
    encryption_configured = bool(passphrase and len(passphrase) >= 8)

    db_size_bytes = 0
    if cfg.v2_database_url.startswith("sqlite:///") and ":memory:" not in cfg.v2_database_url:
        db_path = Path(cfg.v2_database_url.removeprefix("sqlite:///"))
        if db_path.is_file():
            db_size_bytes = db_path.stat().st_size

    backup_files: List[Path] = []
    if backup_dir.exists():
        backup_files = sorted(
            [p for p in backup_dir.glob("*.db") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    all_bkp_count, all_bkp_bytes = _dir_usage(backup_dir)

    latest_backup_at: Optional[str] = None
    latest_backup_name: Optional[str] = None
    latest_backup_sha256: Optional[str] = None
    latest_backup_size_bytes = 0
    integrity_status = "UNAVAILABLE"
    integrity_detail = "No SQLite backup files found yet."

    if backup_files:
        latest = backup_files[0]
        latest_backup_name = latest.name
        latest_backup_size_bytes = latest.stat().st_size
        latest_backup_at = datetime.fromtimestamp(latest.stat().st_mtime, tz=timezone.utc).isoformat()
        latest_backup_sha256 = hashlib.sha256(latest.read_bytes()).hexdigest()
        try:
            _verify_sqlite_integrity(latest)
            integrity_status = "VERIFIED"
            integrity_detail = "PRAGMA integrity_check passed."
        except Exception as exc:
            integrity_status = "FAILED"
            integrity_detail = str(exc)[:200]

    offsite_status = "NOT_CONFIGURED"
    offsite_encrypted = False
    offsite_last_sync_at: Optional[str] = None
    offsite_latest_file: Optional[str] = None
    offsite_detail = "No offsite backup manifest found yet."
    checksum_status = "VERIFIED" if latest_backup_sha256 else "UNAVAILABLE"

    if offsite_dir.exists() and (offsite_dir / "latest_manifest.json").is_file():
        try:
            manifest = verify_backup_manifest(offsite_dir)
            offsite_status = "VERIFIED"
            checksum_status = "VERIFIED"
            offsite_encrypted = bool(manifest.get("encrypted", False))
            offsite_last_sync_at = str(manifest.get("updated_at") or "") or None
            offsite_latest_file = str(manifest.get("latest_file") or "") or None
            offsite_detail = "Offsite manifest SHA-256 verified."
        except Exception as exc:
            offsite_status = "FAILED"
            checksum_status = "MISMATCH" if "mismatch" in str(exc).lower() else "FAILED"
            offsite_detail = str(exc)[:200]

    worker_meta = _read_json_file(backup_dir / ".backup_worker_status.json")
    worker_heartbeat_at: Optional[str] = None
    last_failure_at: Optional[str] = None
    last_failure_message: Optional[str] = None
    worker_status = "UNAVAILABLE"

    if worker_meta:
        worker_heartbeat_at = str(worker_meta.get("last_heartbeat_at") or "") or None
        last_failure_at = str(worker_meta.get("last_failure_at") or "") or None
        last_failure_message = str(worker_meta.get("last_failure_message") or "") or None
        last_success_dt = _parse_iso(str(worker_meta.get("last_success_at") or ""))
        last_failure_dt = _parse_iso(last_failure_at)
        hb_dt = _parse_iso(worker_heartbeat_at)
        now_utc = datetime.now(timezone.utc)
        if last_failure_dt and (not last_success_dt or last_failure_dt >= last_success_dt):
            worker_status = "FAILED"
        elif hb_dt and (now_utc - hb_dt) <= timedelta(hours=24):
            worker_status = "HEALTHY"
        elif hb_dt:
            worker_status = "STALE"

    restore_meta = _read_json_file(backup_dir / ".restore_verification.json")
    last_restore_test_at: Optional[str] = None
    last_restore_test_status = "NOT_RUN"
    last_restore_test_detail: Optional[str] = None
    if restore_meta:
        last_restore_test_at = str(restore_meta.get("verified_at") or "") or None
        last_restore_test_status = str(restore_meta.get("status") or "NOT_RUN")
        bkp_file = restore_meta.get("backup_file") or "backup"
        tbl_cnt = restore_meta.get("tables_count")
        last_restore_test_detail = (
            f"{bkp_file} ({tbl_cnt} tables verified)" if tbl_cnt is not None else str(bkp_file)
        )

    return {
        "database_size_bytes": db_size_bytes,
        "invoice_storage_files": storage_files,
        "invoice_storage_bytes": storage_bytes,
        "backup_files_count": all_bkp_count,
        "backup_total_bytes": all_bkp_bytes,
        "latest_backup_name": latest_backup_name,
        "latest_backup_at": latest_backup_at,
        "latest_backup_sha256": latest_backup_sha256,
        "latest_backup_size_bytes": latest_backup_size_bytes,
        "integrity_status": integrity_status,
        "integrity_detail": integrity_detail,
        "encryption_configured": encryption_configured,
        "checksum_status": checksum_status,
        "offsite_status": offsite_status,
        "offsite_encrypted": offsite_encrypted,
        "offsite_last_sync_at": offsite_last_sync_at,
        "offsite_latest_file": offsite_latest_file,
        "offsite_detail": offsite_detail,
        "worker_status": worker_status,
        "worker_heartbeat_at": worker_heartbeat_at,
        "last_failure_at": last_failure_at,
        "last_failure_message": last_failure_message,
        "last_restore_test_at": last_restore_test_at,
        "last_restore_test_status": last_restore_test_status,
        "last_restore_test_detail": last_restore_test_detail,
    }


def run_manual_backup(cfg: Settings) -> Dict[str, Any]:
    if not cfg.v2_database_url.startswith("sqlite:///") or ":memory:" in cfg.v2_database_url:
        raise RuntimeError("Manual SQLite backup is only supported for file-backed SQLite databases.")

    source_db = Path(cfg.v2_database_url.removeprefix("sqlite:///"))
    backup_dir, offsite_dir = _resolve_backup_dirs(cfg)
    passphrase = _get_backup_passphrase()

    try:
        backup_file = backup_sqlite_database(source_db, backup_dir, keep_last=14)
        verify_target = backup_file
        storage_verify_target: Optional[Path] = None

        if offsite_dir.exists() or offsite_dir.parent.exists():
            verify_target = mirror_backup_file(
                backup_file,
                offsite_dir,
                keep_last=14,
                encryption_passphrase=passphrase,
            )
            if cfg.storage_path.exists():
                archive_base = backup_dir.resolve() / f"invoices_{backup_file.stem}"
                archive_path = Path(
                    shutil.make_archive(str(archive_base), "gztar", root_dir=str(cfg.storage_path))
                )
                storage_verify_target = mirror_backup_file(
                    archive_path,
                    offsite_dir,
                    keep_last=14,
                    encryption_passphrase=passphrase,
                )

        verify_backup_restore(
            verify_target,
            passphrase=passphrase if verify_target.suffix == ".enc" else None,
            storage_archive=storage_verify_target,
            record_dir=backup_dir,
        )
        _record_worker_status(
            backup_dir,
            success_at=datetime.now(timezone.utc).isoformat(),
            encrypted=bool(passphrase and (offsite_dir.exists() or offsite_dir.parent.exists())),
            offsite_sync_ok=offsite_dir.exists(),
        )
    except Exception as exc:
        _record_worker_status(
            backup_dir,
            failure_at=datetime.now(timezone.utc).isoformat(),
            failure_message=str(exc),
            offsite_sync_ok=False,
        )
        raise

    return get_backup_intelligence(cfg)
