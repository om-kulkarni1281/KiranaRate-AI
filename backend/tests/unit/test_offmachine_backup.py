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


def test_backup_failure_modes_and_intelligence_status(
    migrated_db_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import errno
    import scripts.backup_db as bkp_mod
    from cryptography.exceptions import InvalidTag
    from app.core.config import Settings
    from app.services.backup_intel import get_backup_intelligence
    from scripts.backup_db import (
        _record_worker_status,
        backup_sqlite_database,
        main as backup_main,
        mirror_backup_file,
        restore_sqlite_database,
        restore_storage_archive,
        verify_backup_manifest,
        verify_backup_restore,
    )

    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    data_dir = tmp_path / "data"
    storage_dir = data_dir / "invoices"
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / "sample.jpg").write_bytes(b"FAKEJPEG")
    backup_dir = tmp_path / "backups"
    offsite_dir = tmp_path / "backups_offsite"

    # Configure KIRANAIQ_BACKUP_PASSPHRASE (preferred env var)
    passphrase = "ProdGradePassphrase!2026"
    monkeypatch.setenv("KIRANAIQ_BACKUP_PASSPHRASE", passphrase)
    monkeypatch.setenv("KIRANAIQ_OFFSITE_BACKUP_DIR", str(offsite_dir))

    assert backup_main(["backup", "--source", str(db_file), "--out-dir", str(backup_dir)]) == 0
    manifest = verify_backup_manifest(offsite_dir)
    enc_file = offsite_dir / str(manifest["latest_file"])
    assert enc_file.suffix == ".enc"

    # 1. Missing encryption passphrase
    with pytest.raises(ValueError, match="Passphrase is required"):
        restore_sqlite_database(enc_file, tmp_path / "r_missing.db", passphrase=None)
    with pytest.raises(ValueError, match="Passphrase is required"):
        restore_storage_archive(enc_file, tmp_path / "r_missing_dir", passphrase=None)

    # 2. Invalid passphrase
    with pytest.raises(InvalidTag):
        restore_sqlite_database(enc_file, tmp_path / "r_wrong.db", passphrase="WrongPassphrase!999")

    # 3. Corrupted encrypted backup (tampered header & tampered ciphertext)
    bad_hdr = tmp_path / "bad_header.db.enc"
    bad_hdr.write_bytes(b"BADHDR01" + enc_file.read_bytes()[8:])
    with pytest.raises(ValueError, match="Invalid encrypted backup file header"):
        restore_sqlite_database(bad_hdr, tmp_path / "r_bad_hdr.db", passphrase=passphrase)

    bad_ct = tmp_path / "bad_cipher.db.enc"
    raw = bytearray(enc_file.read_bytes())
    raw[-1] ^= 0xFF
    bad_ct.write_bytes(bytes(raw))
    with pytest.raises(InvalidTag):
        restore_sqlite_database(bad_ct, tmp_path / "r_bad_ct.db", passphrase=passphrase)

    # 4. Isolated restore verification succeeds & records metadata
    res = verify_backup_restore(enc_file, passphrase=passphrase, record_dir=backup_dir)
    assert res["status"] == "PASSED"
    assert res["sqlite_integrity"] == "ok"
    assert res["encrypted"] is True

    # 5. Backup intelligence reports healthy when worker status recorded, UNAVAILABLE when missing
    cfg = Settings(
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage_dir),
    )
    intel_unavail = get_backup_intelligence(cfg)
    assert intel_unavail["worker_status"] == "UNAVAILABLE"
    assert intel_unavail["encryption_configured"] is True
    assert intel_unavail["checksum_status"] == "VERIFIED"
    assert intel_unavail["last_restore_test_status"] == "PASSED"

    _record_worker_status(
        backup_dir,
        success_at="2099-01-01T00:00:00+00:00",
        heartbeat_at="2099-01-01T00:00:00+00:00",
        encrypted=True,
        offsite_sync_ok=True,
    )
    assert get_backup_intelligence(cfg)["worker_status"] == "HEALTHY"

    _record_worker_status(
        backup_dir,
        failure_at="2099-01-02T00:00:00+00:00",
        failure_message="Offsite sync failed token=SECRET123",
        offsite_sync_ok=False,
    )
    intel_fail = get_backup_intelligence(cfg)
    assert intel_fail["worker_status"] == "FAILED"
    assert "SECRET123" not in (intel_fail["last_failure_message"] or "")
    assert "[redacted]" in (intel_fail["last_failure_message"] or "")

    # 6. Checksum mismatch detected in offsite manifest
    (offsite_dir / "latest_manifest.json").write_text(
        json.dumps({**manifest, "sha256": "0" * 64}), encoding="utf-8"
    )
    intel_mismatch = get_backup_intelligence(cfg)
    assert intel_mismatch["offsite_status"] == "FAILED"
    assert intel_mismatch["checksum_status"] == "MISMATCH"

    # 7. Insufficient storage (ENOSPC) leaves previous valid encrypted artifact untouched
    snap = backup_sqlite_database(db_file, backup_dir, keep_last=5)
    def _enospc(*_a, **_kw):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(bkp_mod, "encrypt_backup_file", _enospc)
    with pytest.raises(OSError):
        mirror_backup_file(snap, offsite_dir, keep_last=5, encryption_passphrase=passphrase)
    assert enc_file.is_file()
    assert not list(offsite_dir.glob(".*.tmp"))


def test_sync_encrypted_offsite_stages_only_encrypted_artifacts(
    migrated_db_url: str,
    tmp_path: Path,
) -> None:
    import shutil
    import sys
    from scripts.backup_db import (
        backup_sqlite_database,
        mirror_backup_file,
        sync_encrypted_offsite,
    )

    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    backup_dir = tmp_path / "backups"
    offsite_dir = tmp_path / "offsite"
    remote_dir = tmp_path / "remote_cloud"
    remote_dir.mkdir(parents=True, exist_ok=True)
    passphrase = "SyncEncryptionPass!2026"

    snap = backup_sqlite_database(db_file, backup_dir, keep_last=5)
    # Create an unencrypted legacy file in offsite_dir alongside an encrypted one
    unenc = mirror_backup_file(snap, offsite_dir, keep_last=5, encryption_passphrase=None)
    assert unenc.suffix == ".db"

    # Refuses to sync while latest_manifest.json is unencrypted
    with pytest.raises(RuntimeError, match="not marked encrypted"):
        sync_encrypted_offsite(offsite_dir, "echo {SRC}")

    # Now mirror encrypted backup so latest_manifest.json is encrypted
    enc = mirror_backup_file(snap, offsite_dir, keep_last=5, encryption_passphrase=passphrase)
    assert enc.suffix == ".enc"

    # Sync command copies {SRC} into remote_dir -> must include ONLY .enc, .enc.sha256, latest_manifest.json
    copy_script = tmp_path / "copy_stage.py"
    copy_script.write_text(
        "import shutil, sys; from pathlib import Path\n"
        "src, dst = Path(sys.argv[1]), Path(sys.argv[2])\n"
        "for f in src.iterdir():\n"
        "    if f.is_file(): shutil.copy2(f, dst / f.name)\n",
        encoding="utf-8",
    )
    ok = sync_encrypted_offsite(
        offsite_dir,
        f'"{sys.executable}" "{copy_script}" {{SRC}} "{remote_dir}"',
        retries=1,
    )
    assert ok is True
    remote_names = {p.name for p in remote_dir.iterdir() if p.is_file()}
    assert enc.name in remote_names
    assert f"{enc.name}.sha256" in remote_names
    assert "latest_manifest.json" in remote_names
    assert unenc.name not in remote_names
    assert hashlib.sha256((remote_dir / enc.name).read_bytes()).hexdigest() == hashlib.sha256(enc.read_bytes()).hexdigest()

    # Failed sync returns False and preserves local backups
    assert sync_encrypted_offsite(offsite_dir, "nonexistent_rclone_cmd {SRC}", retries=0) is False
    assert enc.is_file()


def test_postgres_backup_url_normalization_and_error_redaction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess
    from scripts.backup_db import backup_postgres_database, normalize_pg_url

    assert (
        normalize_pg_url("postgresql+psycopg://u:secretpass@postgres:5432/db")
        == "postgresql://u:secretpass@postgres:5432/db"
    )
    assert normalize_pg_url("postgresql://u:p@host:5432/db") == "postgresql://u:p@host:5432/db"

    def _fake_run(*_args, **_kwargs):
        return subprocess.CompletedProcess(
            args=["pg_dump"],
            returncode=1,
            stdout="",
            stderr="pg_dump: error connecting to postgresql://u:TopSecretPass@postgres:5432/db",
        )

    monkeypatch.setattr(subprocess, "run", _fake_run)
    with pytest.raises(RuntimeError, match="pg_dump failed") as exc_info:
        backup_postgres_database("postgresql+psycopg://u:TopSecretPass@postgres:5432/db", tmp_path / "bkp")
    assert "TopSecretPass" not in str(exc_info.value)
    assert "[redacted]" in str(exc_info.value)
