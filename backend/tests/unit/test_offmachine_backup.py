"""Tests for off-machine backup mirroring (with SHA-256) and authenticated ZIP download."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.backup_db import backup_sqlite_database, mirror_backup_file


def test_mirror_backup_file_writes_sha256_and_enforces_retention(
    migrated_db_url: str, tmp_path: Path
) -> None:
    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    local_dir = tmp_path / "backups"
    mirror_dir = tmp_path / "offsite_drive"

    snap = backup_sqlite_database(db_file, local_dir, keep_last=5)
    mirrored = mirror_backup_file(snap, mirror_dir, keep_last=2)

    assert mirrored.is_file()
    sha_file = Path(f"{mirrored}.sha256")
    assert sha_file.is_file()
    expected_hash = hashlib.sha256(mirrored.read_bytes()).hexdigest()
    assert expected_hash in sha_file.read_text(encoding="utf-8")
    manifest = json.loads((mirror_dir / "latest_manifest.json").read_text(encoding="utf-8"))
    assert manifest["latest_file"] == mirrored.name
    assert manifest["sha256"] == expected_hash


def test_backup_cli_uses_env_offsite_mirror_dir(
    migrated_db_url: str, tmp_path: Path, monkeypatch
) -> None:
    from scripts.backup_db import main as backup_main

    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    local_dir = tmp_path / "local_bkp"
    offsite_dir = tmp_path / "cloud_sync_folder"
    monkeypatch.setenv("KIRANAIQ_OFFSITE_BACKUP_DIR", str(offsite_dir))

    rc = backup_main(["backup", "--source", str(db_file), "--out-dir", str(local_dir)])
    assert rc == 0
    assert (offsite_dir / "latest_manifest.json").is_file()


def test_offmachine_backup_zip_download_requires_auth_and_contains_snapshot(
    client: TestClient,
) -> None:
    assert client.get("/api/v1/system/backup/download").status_code == 401

    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    su = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "backupadmin",
            "email": "backup@kiranaiq.in",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert su.status_code == 201
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    li = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "backupadmin", "password": "StrongPassword123"},
    )
    assert li.status_code == 200

    res = client.get("/api/v1/system/backup/download")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(res.content), mode="r") as zf:
        names = set(zf.namelist())
        assert "kiranaiq_v2_snapshot.db" in names
        assert "manifest.json" in names
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert manifest["db_integrity"] == "ok"


def test_store_owner_cannot_download_full_system_backup_and_metrics_are_scoped(
    client: TestClient,
) -> None:
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    su = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "primaryadmin",
            "email": "primary@kiranaiq.in",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert su.status_code == 201

    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    reg = client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={
            "store_name": "Secondary Store",
            "owner_name": "Ramesh",
            "email": "ramesh@secondary.in",
            "username": "rameshstore",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert reg.status_code == 201

    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    li = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "rameshstore", "password": "StrongPassword123"},
    )
    assert li.status_code == 200

    res = client.get("/api/v1/system/backup/download")
    assert res.status_code == 403

    metrics = client.get("/api/v1/system/metrics")
    assert metrics.status_code == 200
    body = metrics.json()
    assert body["database"]["db_size_bytes"] == 0
    assert body["storage"]["backup_files_count"] == 0
    assert body["storage"]["invoice_files_count"] == 0


def test_encrypted_offsite_backup_and_restore(
    migrated_db_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cryptography.exceptions import InvalidTag
    from scripts.backup_db import main as backup_main
    from scripts.backup_db import restore_sqlite_database

    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    local_dir = tmp_path / "local_bkp"
    offsite_dir = tmp_path / "encrypted_offsite"
    monkeypatch.setenv("KIRANAIQ_OFFSITE_BACKUP_DIR", str(offsite_dir))
    monkeypatch.setenv("KIRANAIQ_BACKUP_ENCRYPTION_KEY", "SuperSecretBackupKey!2026")

    rc = backup_main(["backup", "--source", str(db_file), "--out-dir", str(local_dir)])
    assert rc == 0

    manifest = json.loads((offsite_dir / "latest_manifest.json").read_text(encoding="utf-8"))
    assert manifest["encrypted"] is True
    assert manifest["latest_file"].endswith(".db.enc")
    enc_path = offsite_dir / manifest["latest_file"]
    assert enc_path.is_file()
    assert enc_path.read_bytes().startswith(b"KIQENC01")

    restored_db = tmp_path / "restored.db"
    with pytest.raises(InvalidTag):
        restore_sqlite_database(enc_path, restored_db, passphrase="WrongPassphrase123")

    restore_sqlite_database(enc_path, restored_db, passphrase="SuperSecretBackupKey!2026")
    assert restored_db.is_file()


def test_disaster_recovery_atomic_interrupted_sync_and_storage_restore(
    migrated_db_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import shutil
    import sqlite3
    from scripts.backup_db import (
        backup_sqlite_database,
        mirror_backup_file,
        restore_sqlite_database,
        restore_storage_archive,
        run_offsite_sync_command,
        verify_backup_manifest,
    )
    import scripts.backup_db as bkp_mod

    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    storage_src = tmp_path / "storage_src"
    storage_src.mkdir(parents=True, exist_ok=True)
    (storage_src / "inv_001.png").write_bytes(b"\x89PNG\r\n\x1a\nFAKEIMGDATA")

    local_dir = tmp_path / "local_bkp"
    offsite_dir = tmp_path / "offsite_dr"
    passphrase = "DisasterRecoveryKey!2026"

    # 1. Create encrypted DB backup + encrypted storage archive
    snap = backup_sqlite_database(db_file, local_dir, keep_last=5)
    enc_db = mirror_backup_file(snap, offsite_dir, keep_last=5, encryption_passphrase=passphrase)
    manifest = verify_backup_manifest(offsite_dir)
    assert manifest["latest_file"] == enc_db.name

    archive_path = Path(shutil.make_archive(str(local_dir / "invoices_snap"), "gztar", root_dir=str(storage_src)))
    enc_archive = mirror_backup_file(archive_path, offsite_dir, keep_last=5, encryption_passphrase=passphrase)

    # 2. Simulate interrupted mirror write -> previous valid encrypted DB & manifest must remain intact
    def _boom(*_args, **_kwargs):
        raise OSError("Simulated USB drive disconnect mid-write")

    monkeypatch.setattr(bkp_mod, "encrypt_backup_file", _boom)
    with pytest.raises(OSError):
        mirror_backup_file(snap, offsite_dir, keep_last=5, encryption_passphrase=passphrase)

    assert enc_db.is_file()
    assert not list(offsite_dir.glob(".*.tmp"))
    assert verify_backup_manifest(offsite_dir)["latest_file"] == enc_archive.name

    # 3. Failed sync command retries safely and redacts secrets
    assert run_offsite_sync_command("nonexistent_sync_cli_binary --token=SECRET_VAL", retries=1) is False

    # 4. Restore encrypted DB + encrypted invoice storage into temporary recovery directories
    rec_db = tmp_path / "recovery" / "kiranaiq_v2.db"
    rec_storage = tmp_path / "recovery" / "storage"
    restore_sqlite_database(enc_db, rec_db, passphrase=passphrase)
    restored_count = restore_storage_archive(enc_archive, rec_storage, passphrase=passphrase)

    assert restored_count == 1
    assert (rec_storage / "inv_001.png").read_bytes() == b"\x89PNG\r\n\x1a\nFAKEIMGDATA"
    conn = sqlite3.connect(rec_db)
    assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
    conn.close()
