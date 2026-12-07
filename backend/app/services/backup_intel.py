"""Backup integrity, offsite sync status, and manual backup trigger service."""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import Settings
from scripts.backup_db import (
    _verify_sqlite_integrity,
    backup_sqlite_database,
    mirror_backup_file,
    verify_backup_manifest,
)


def _resolve_backup_dirs(cfg: Settings) -> tuple[Path, Path]:
    backup_dir = (
        Path("/app/backups")
        if Path("/app/backups").exists()
        else cfg.storage_path.parent.parent / "backups"
    )
    offsite_dir = (
        Path("/app/offsite_backups")
        if Path("/app/offsite_backups").exists()
        else cfg.storage_path.parent.parent / "backups_offsite"
    )
    return backup_dir, offsite_dir


def _dir_usage(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    files = [p for p in path.iterdir() if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def get_backup_intelligence(cfg: Settings) -> Dict[str, Any]:
    backup_dir, offsite_dir = _resolve_backup_dirs(cfg)
    storage_files, storage_bytes = _dir_usage(cfg.storage_path)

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
    integrity_status = "UNAVAILABLE"
    integrity_detail = "No SQLite backup files found yet."

    if backup_files:
        latest = backup_files[0]
        latest_backup_name = latest.name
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
    if offsite_dir.exists() and (offsite_dir / "latest_manifest.json").is_file():
        try:
            manifest = verify_backup_manifest(offsite_dir)
            offsite_status = "VERIFIED"
            offsite_encrypted = bool(manifest.get("encrypted", False))
            offsite_last_sync_at = str(manifest.get("updated_at") or "") or None
            offsite_latest_file = str(manifest.get("latest_file") or "") or None
            offsite_detail = "Offsite manifest SHA-256 verified."
        except Exception as exc:
            offsite_status = "FAILED"
            offsite_detail = str(exc)[:200]

    return {
        "database_size_bytes": db_size_bytes,
        "invoice_storage_files": storage_files,
        "invoice_storage_bytes": storage_bytes,
        "backup_files_count": all_bkp_count,
        "backup_total_bytes": all_bkp_bytes,
        "latest_backup_name": latest_backup_name,
        "latest_backup_at": latest_backup_at,
        "latest_backup_sha256": latest_backup_sha256,
        "integrity_status": integrity_status,
        "integrity_detail": integrity_detail,
        "offsite_status": offsite_status,
        "offsite_encrypted": offsite_encrypted,
        "offsite_last_sync_at": offsite_last_sync_at,
        "offsite_latest_file": offsite_latest_file,
        "offsite_detail": offsite_detail,
    }


def run_manual_backup(cfg: Settings) -> Dict[str, Any]:
    if not cfg.v2_database_url.startswith("sqlite:///") or ":memory:" in cfg.v2_database_url:
        raise RuntimeError("Manual SQLite backup is only supported for file-backed SQLite databases.")

    source_db = Path(cfg.v2_database_url.removeprefix("sqlite:///"))
    backup_dir, offsite_dir = _resolve_backup_dirs(cfg)
    backup_file = backup_sqlite_database(source_db, backup_dir, keep_last=14)

    passphrase = (os.getenv("KIRANAIQ_BACKUP_PASSPHRASE") or "").strip() or None
    if offsite_dir.exists() or offsite_dir.parent.exists():
        mirror_backup_file(
            backup_file,
            offsite_dir,
            keep_last=14,
            encryption_passphrase=passphrase,
        )

    return get_backup_intelligence(cfg)
