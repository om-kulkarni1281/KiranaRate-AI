"""Tests for P5: dedicated worker cycle, encrypted offsite backups, and DB migration helper."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.models import InvoiceStatus, ObservabilityRollup
from app.providers.ai import MockInvoiceExtractor
from app.providers.notifications import MockNotificationProvider
from app.services.invoice_intake import ingest_invoice_bytes
from scripts.backup_db import (
    _verify_sqlite_integrity,
    backup_sqlite_database,
    decrypt_backup_file,
    mirror_backup_file,
    verify_backup_manifest,
)
from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres, verify_row_parity
from scripts.worker import run_worker_cycle


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color=(240, 240, 240)).save(buf, format="PNG")
    return buf.getvalue()


def test_p5_worker_cycle_encrypted_backup_and_migration_parity(
    migrated_db_url: str, tmp_path: Path
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage = tmp_path / "storage"
    cfg = Settings(
        app_env="test",
        secret_key="test-secret-key-for-p5-worker-and-backup",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage),
        rate_limit_enabled=False,
        notification_sweep_enabled=False,
    )

    with SessionLocal() as db:
        inv = ingest_invoice_bytes(
            db,
            storage_dir=storage,
            raw_bytes=_png_bytes(),
            mime_type="image/png",
        )
        inv_id = inv.id

    res = run_worker_cycle(
        session_factory=SessionLocal,
        storage_dir=storage,
        extractor=MockInvoiceExtractor(),
        notification_provider=MockNotificationProvider(),
        cfg=cfg,
    )
    assert res["scanned"] == 1

    with SessionLocal() as db:
        from app.models import Invoice

        db_inv = db.scalar(select(Invoice).where(Invoice.id == inv_id))
        assert db_inv is not None
        assert db_inv.status == InvoiceStatus.PENDING_REVIEW  # Never auto-approved
        assert db.scalar(select(ObservabilityRollup)) is not None

    # Encrypted offsite backup round-trip
    src_db = Path(migrated_db_url.removeprefix("sqlite:///"))
    backup_dir = tmp_path / "backups"
    offsite_dir = tmp_path / "offsite"
    bkp = backup_sqlite_database(src_db, backup_dir)
    enc = mirror_backup_file(bkp, offsite_dir, encryption_passphrase="StrongPassphrase!123")
    manifest = verify_backup_manifest(offsite_dir)
    assert manifest["encrypted"] is True

    decrypted = tmp_path / "restored.db"
    decrypt_backup_file(enc, decrypted, "StrongPassphrase!123")
    _verify_sqlite_integrity(decrypted)

    # Migration helper parity check & non-Postgres guard
    with pytest.raises(ValueError):
        migrate_sqlite_to_postgres(source_url=migrated_db_url, target_url=migrated_db_url)

    parity = verify_row_parity(migrated_db_url, f"sqlite:///{decrypted.as_posix()}")
    assert parity["invoices"] == (1, 1)
    engine.dispose()
