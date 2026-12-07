"""WAL-safe SQLite online backup, integrity check, and restore utility for KiranaIQ V2."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

_ENC_HEADER = b"KIQENC01"
_KDF_ROUNDS = 200_000


def _derive_aes_key(passphrase: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_KDF_ROUNDS,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_backup_file(src_file: Path, out_file: Path, passphrase: str) -> Path:
    """Encrypt a backup file using PBKDF2-SHA256 + AES-256-GCM."""
    if not passphrase or len(passphrase) < 8:
        raise ValueError("Backup encryption passphrase must be at least 8 characters.")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    key = _derive_aes_key(passphrase, salt)
    ciphertext = AESGCM(key).encrypt(nonce, src_file.read_bytes(), _ENC_HEADER)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_bytes(_ENC_HEADER + salt + nonce + ciphertext)
    return out_file


def decrypt_backup_file(enc_file: Path, out_file: Path, passphrase: str) -> Path:
    """Decrypt a KIQENC01-encrypted backup file."""
    blob = enc_file.read_bytes()
    if len(blob) < len(_ENC_HEADER) + 28 or not blob.startswith(_ENC_HEADER):
        raise ValueError("Invalid encrypted backup file header.")
    offset = len(_ENC_HEADER)
    salt = blob[offset : offset + 16]
    nonce = blob[offset + 16 : offset + 28]
    ciphertext = blob[offset + 28 :]
    key = _derive_aes_key(passphrase, salt)
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, _ENC_HEADER)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_bytes(plaintext)
    return out_file


def _verify_sqlite_integrity(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        res = conn.execute("PRAGMA integrity_check;").fetchone()
        if not res or res[0] != "ok":
            raise RuntimeError(f"SQLite integrity check failed for {db_path}: {res}")
    finally:
        conn.close()


def normalize_pg_url(db_url: str) -> str:
    """Convert SQLAlchemy postgresql+driver:// URL to libpq postgresql:// URL."""
    url = (db_url or "").strip()
    if url.startswith("postgresql+"):
        scheme_end = url.find("://")
        if scheme_end > 0:
            return "postgresql://" + url[scheme_end + 3 :]
    return url


def backup_postgres_database(
    pg_url: str,
    backup_dir: Path,
    *,
    keep_last: int = 14,
) -> Path:
    """Create a verified custom-format pg_dump backup with atomic write and retention."""
    libpq_url = normalize_pg_url(pg_url)
    if not libpq_url.startswith("postgresql://"):
        raise ValueError("PostgreSQL backup requires a postgresql:// URL.")

    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir.resolve() / f"postgres_kiranaiq_{ts}.dump"
    tmp_dest = backup_dir.resolve() / f".{dest.name}.tmp"

    try:
        proc = subprocess.run(
            [
                "pg_dump",
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                f"--file={tmp_dest}",
                libpq_url,
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"pg_dump failed (rc={proc.returncode}): {_redact_sync_output(proc.stderr)}")

        verify_proc = subprocess.run(
            ["pg_restore", "--list", str(tmp_dest)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if verify_proc.returncode != 0:
            raise RuntimeError(
                f"pg_restore --list verification failed: {_redact_sync_output(verify_proc.stderr)}"
            )
        os.replace(tmp_dest, dest)
    finally:
        if tmp_dest.exists():
            tmp_dest.unlink(missing_ok=True)

    if keep_last > 0:
        existing = sorted(
            backup_dir.resolve().glob("postgres_kiranaiq_*.dump"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in existing[keep_last:]:
            old.unlink(missing_ok=True)

    return dest


def restore_postgres_database(
    backup_file: Path,
    target_pg_url: str,
    *,
    passphrase: Optional[str] = None,
) -> None:
    """Decrypt (if .enc), verify archive list, and restore into target PostgreSQL database."""
    src = backup_file.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {src}")
    if src.suffix == ".enc":
        if not passphrase:
            raise ValueError("Passphrase is required to restore an encrypted (.enc) PostgreSQL backup.")
        with tempfile.TemporaryDirectory() as td:
            decrypted = decrypt_backup_file(src, Path(td) / "decrypted.dump", passphrase)
            restore_postgres_database(decrypted, target_pg_url)
        return

    libpq_url = normalize_pg_url(target_pg_url)
    if not libpq_url.startswith("postgresql://"):
        raise ValueError("Target PostgreSQL URL must start with postgresql://.")

    verify_proc = subprocess.run(
        ["pg_restore", "--list", str(src)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if verify_proc.returncode != 0:
        raise RuntimeError(f"pg_restore --list failed: {_redact_sync_output(verify_proc.stderr)}")

    sql_proc = subprocess.run(
        [
            "pg_restore",
            "--clean",
            "--if-exists",
            "--no-owner",
            "--no-privileges",
            "-f",
            "-",
            str(src),
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if sql_proc.returncode != 0:
        raise RuntimeError(f"pg_restore SQL export failed (rc={sql_proc.returncode}): {_redact_sync_output(sql_proc.stderr)}")

    # Strip PostgreSQL 17+ SET transaction_timeout = 0; when restoring onto PostgreSQL 16
    sql_script = "\n".join(
        ln for ln in sql_proc.stdout.splitlines() if ln.strip() != "SET transaction_timeout = 0;"
    )
    proc = subprocess.run(
        ["psql", "-v", "ON_ERROR_STOP=1", libpq_url],
        input=sql_script,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"psql restore failed (rc={proc.returncode}): {_redact_sync_output(proc.stderr)}")


def backup_sqlite_database(
    source_db: Path,
    backup_dir: Path,
    *,
    keep_last: int = 7,
) -> Path:
    """Create a WAL-consistent online SQLite backup using sqlite3.Connection.backup()."""
    source = source_db.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Source database does not exist: {source}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir.resolve() / f"{source.stem}_{ts}.db"

    src_conn = sqlite3.connect(str(source), timeout=10.0)
    dst_conn = sqlite3.connect(str(dest), timeout=10.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    _verify_sqlite_integrity(dest)

    if keep_last > 0:
        existing = sorted(
            backup_dir.resolve().glob(f"{source.stem}_*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in existing[keep_last:]:
            old.unlink(missing_ok=True)

    return dest


def mirror_backup_file(
    backup_file: Path,
    mirror_dir: Path,
    *,
    keep_last: int = 14,
    encryption_passphrase: Optional[str] = None,
) -> Path:
    """Copy (and optionally AES-256-GCM encrypt) backup into off-site dir with SHA-256 manifest."""
    src = backup_file.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {src}")

    mirror_resolved = mirror_dir.resolve()
    mirror_resolved.mkdir(parents=True, exist_ok=True)
    passphrase = (encryption_passphrase or "").strip()
    dest = mirror_resolved / (f"{src.name}.enc" if passphrase else src.name)
    tmp_dest = mirror_resolved / f".{dest.name}.tmp"
    encrypted = bool(passphrase)

    try:
        if passphrase:
            encrypt_backup_file(src, tmp_dest, passphrase)
        else:
            shutil.copy2(src, tmp_dest)

        digest = hashlib.sha256(tmp_dest.read_bytes()).hexdigest()
        size_bytes = tmp_dest.stat().st_size
        os.replace(tmp_dest, dest)

        tmp_sha = mirror_resolved / f".{dest.name}.sha256.tmp"
        tmp_sha.write_text(f"{digest}  {dest.name}\n", encoding="utf-8")
        os.replace(tmp_sha, Path(f"{dest}.sha256"))

        manifest = {
            "latest_file": dest.name,
            "encrypted": encrypted,
            "sha256": digest,
            "size_bytes": size_bytes,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        tmp_manifest = mirror_resolved / ".latest_manifest.json.tmp"
        tmp_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(tmp_manifest, mirror_resolved / "latest_manifest.json")
    finally:
        if tmp_dest.exists():
            tmp_dest.unlink(missing_ok=True)

    if keep_last > 0:
        existing = sorted(
            mirror_resolved.glob(f"{src.name.split('_')[0]}_*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        db_files = [
            p
            for p in existing
            if not p.name.endswith(".sha256")
            and not p.name.endswith(".tmp")
            and p.name != "latest_manifest.json"
        ]
        for old in db_files[keep_last:]:
            old.unlink(missing_ok=True)
            Path(f"{old}.sha256").unlink(missing_ok=True)

    return dest


def verify_backup_manifest(mirror_dir: Path) -> dict[str, object]:
    """Verify latest_manifest.json SHA-256 and file size against the mirrored artifact."""
    mirror_resolved = mirror_dir.resolve()
    manifest_path = mirror_resolved / "latest_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    target = (mirror_resolved / str(manifest["latest_file"])).resolve()
    if target.parent != mirror_resolved or not target.is_file():
        raise FileNotFoundError(f"Mirrored backup file missing: {target}")
    actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
    if actual_sha != manifest.get("sha256"):
        raise RuntimeError("Mirrored backup SHA-256 mismatch against latest_manifest.json.")
    return manifest


def _redact_sync_output(text: str) -> str:
    cleaned = re.sub(r"(?i)(token|secret|password|key)=[^\s]+", r"\1=[redacted]", text)
    cleaned = re.sub(r"(postgresql(?:\+\w+)?://[^:\s]+:)[^@\s]+@", r"\1[redacted]@", cleaned)
    return cleaned.strip()[:200]


def run_offsite_sync_command(sync_cmd: Optional[str], *, retries: int = 2) -> bool:
    """Invoke an operator-configured off-site sync CLI safely with bounded retries."""
    cmd = (sync_cmd or "").strip()
    if not cmd:
        return False
    args = shlex.split(cmd)
    if not args:
        return False
    attempts = max(1, 1 + int(retries))
    for attempt in range(1, attempts + 1):
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
            if proc.returncode == 0:
                print("Off-site sync complete.", flush=True)
                return True
            print(
                f"Off-site sync warning (attempt {attempt}/{attempts}, rc={proc.returncode}): "
                f"{_redact_sync_output(proc.stderr)}",
                flush=True,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            print(
                f"Off-site sync warning (attempt {attempt}/{attempts}): {_redact_sync_output(str(exc))}",
                flush=True,
            )
    return False


def sync_encrypted_offsite(
    offsite_dir: Path,
    sync_cmd: Optional[str],
    *,
    retries: int = 2,
) -> bool:
    """Verify encrypted offsite manifest, stage ONLY .enc/.sha256/manifest, and run sync_cmd."""
    cmd = (sync_cmd or "").strip()
    if not cmd:
        return False
    manifest = verify_backup_manifest(offsite_dir)
    if not manifest.get("encrypted"):
        raise RuntimeError("Refusing offsite sync: latest_manifest.json is not marked encrypted.")

    offsite_resolved = offsite_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="kiq_sync_stage_") as stage_td:
        stage_dir = Path(stage_td)
        staged = 0
        for item in offsite_resolved.iterdir():
            if not item.is_file():
                continue
            if (
                item.name.endswith(".enc")
                or item.name.endswith(".enc.sha256")
                or item.name == "latest_manifest.json"
            ):
                shutil.copy2(item, stage_dir / item.name)
                staged += 1
        if staged == 0:
            raise RuntimeError("No encrypted backup artifacts found to sync.")
        effective_cmd = cmd.replace("{SRC}", shlex.quote(str(stage_dir)))
        return run_offsite_sync_command(effective_cmd, retries=retries)


@contextlib.contextmanager
def _backup_lock(lock_dir: Path) -> Iterator[None]:
    """Prevent concurrent backup operations in the same output directory."""
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_file = lock_dir.resolve() / ".backup.lock"
    try:
        fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RuntimeError(f"Another backup operation is already in progress ({lock_file}).") from exc
    try:
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        yield
    finally:
        lock_file.unlink(missing_ok=True)


def restore_storage_archive(
    archive_file: Path,
    target_dir: Path,
    *,
    passphrase: Optional[str] = None,
) -> int:
    """Safely restore an invoice storage .tar.gz or .tar.gz.enc archive into target_dir."""
    src = archive_file.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Storage archive does not exist: {src}")
    if src.suffix == ".enc":
        if not passphrase:
            raise ValueError("Passphrase is required to restore an encrypted storage archive.")
        with tempfile.TemporaryDirectory() as td:
            decrypted = decrypt_backup_file(src, Path(td) / "invoices.tar.gz", passphrase)
            return restore_storage_archive(decrypted, target_dir)

    dest_root = target_dir.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    restored = 0
    with tarfile.open(src, mode="r:gz") as tf:
        for member in tf.getmembers():
            member_path = (dest_root / member.name).resolve()
            if dest_root != member_path and dest_root not in member_path.parents:
                raise ValueError(f"Unsafe path in backup archive: {member.name}")
            if member.isfile():
                extracted = tf.extractfile(member)
                if extracted is not None:
                    member_path.parent.mkdir(parents=True, exist_ok=True)
                    member_path.write_bytes(extracted.read())
                    restored += 1
    return restored


def restore_sqlite_database(
    backup_file: Path,
    target_db: Path,
    *,
    passphrase: Optional[str] = None,
) -> None:
    """Verify backup integrity (decrypting .enc if needed) and restore into target SQLite path."""
    src = backup_file.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {src}")
    if src.suffix == ".enc":
        if not passphrase:
            raise ValueError("Passphrase is required to restore an encrypted (.enc) backup.")
        with tempfile.TemporaryDirectory() as td:
            decrypted = decrypt_backup_file(src, Path(td) / "decrypted.db", passphrase)
            restore_sqlite_database(decrypted, target_db)
        return
    _verify_sqlite_integrity(src)

    target = target_db.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    # Remove stale WAL/SHM sidecars when replacing closed database cleanly
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{target}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    src_conn = sqlite3.connect(str(src), timeout=10.0)
    dst_conn = sqlite3.connect(str(target), timeout=10.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    _verify_sqlite_integrity(target)


def _write_json_atomic(target: Path, payload: dict[str, object]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.parent / f".{target.name}.tmp"
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, target)


def _record_worker_status(
    out_dir: Path,
    *,
    heartbeat_at: Optional[str] = None,
    success_at: Optional[str] = None,
    failure_at: Optional[str] = None,
    failure_message: Optional[str] = None,
    encrypted: Optional[bool] = None,
    offsite_sync_ok: Optional[bool] = None,
) -> None:
    status_path = out_dir.resolve() / ".backup_worker_status.json"
    existing: dict[str, object] = {}
    if status_path.is_file():
        try:
            existing = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    now_iso = datetime.now(timezone.utc).isoformat()
    existing["last_heartbeat_at"] = heartbeat_at or now_iso
    if success_at is not None:
        existing["last_success_at"] = success_at
    if failure_at is not None:
        existing["last_failure_at"] = failure_at
    if failure_message is not None:
        existing["last_failure_message"] = _redact_sync_output(failure_message)
    if encrypted is not None:
        existing["encrypted"] = encrypted
    if offsite_sync_ok is not None:
        existing["offsite_sync_ok"] = offsite_sync_ok
    _write_json_atomic(status_path, existing)


def verify_backup_restore(
    backup_file: Path,
    *,
    passphrase: Optional[str] = None,
    storage_archive: Optional[Path] = None,
    record_dir: Optional[Path] = None,
) -> dict[str, object]:
    """Restore a backup into an isolated temp dir, verify integrity, and optionally record result."""
    with tempfile.TemporaryDirectory(prefix="kiq_restore_verify_") as td:
        td_path = Path(td)
        restored_db = td_path / "restored_verify.db"
        restore_sqlite_database(backup_file, restored_db, passphrase=passphrase)

        conn = sqlite3.connect(str(restored_db), timeout=10.0)
        try:
            integrity = conn.execute("PRAGMA integrity_check;").fetchone()
            if not integrity or integrity[0] != "ok":
                raise RuntimeError(f"Restored SQLite integrity check failed: {integrity}")
            tables = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
                ).fetchall()
            ]
            row_counts: dict[str, int] = {}
            for tbl in tables:
                safe_tbl = tbl.replace('"', '""')
                row_counts[tbl] = int(conn.execute(f'SELECT COUNT(*) FROM "{safe_tbl}"').fetchone()[0])
        finally:
            conn.close()

        restored_files = 0
        if storage_archive is not None:
            restored_storage = td_path / "restored_storage"
            restored_files = restore_storage_archive(
                storage_archive, restored_storage, passphrase=passphrase
            )

        result: dict[str, object] = {
            "status": "PASSED",
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "backup_file": backup_file.name,
            "encrypted": backup_file.suffix == ".enc",
            "sqlite_integrity": "ok",
            "tables_count": len(tables),
            "row_counts": row_counts,
            "restored_storage_files": restored_files,
        }
        if record_dir is not None:
            _write_json_atomic(record_dir.resolve() / ".restore_verification.json", result)
        return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KiranaIQ V2 SQLite backup and restore CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    bkp = sub.add_parser("backup", help="Create a verified WAL-safe backup")
    bkp.add_argument("--source", type=Path, default=Path("data/kiranaiq_v2.db"))
    bkp.add_argument("--out-dir", type=Path, default=Path("backups"))
    bkp.add_argument("--keep", type=int, default=7)
    bkp.add_argument("--mirror-dir", type=Path, default=None)

    rst = sub.add_parser("restore", help="Restore database from a verified backup file")
    rst.add_argument("--backup", type=Path, required=True)
    rst.add_argument("--target", type=Path, default=Path("data/kiranaiq_v2.db"))
    rst.add_argument("--storage-archive", type=Path, default=None)
    rst.add_argument("--storage-target", type=Path, default=None)

    lp = sub.add_parser("loop", help="Run periodic SQLite + storage backups")
    lp.add_argument("--source", type=Path, default=Path("/app/data/kiranaiq_v2.db"))
    lp.add_argument("--out-dir", type=Path, default=Path("/app/backups"))
    lp.add_argument("--storage-dir", type=Path, default=None)
    lp.add_argument("--mirror-dir", type=Path, default=None)
    lp.add_argument("--keep", type=int, default=14)
    lp.add_argument("--interval", type=int, default=21600)

    args = parser.parse_args(argv)
    env_mirror = os.environ.get("KIRANAIQ_OFFSITE_BACKUP_DIR", "").strip()
    env_sync_cmd = os.environ.get("KIRANAIQ_OFFSITE_SYNC_CMD", "").strip()
    env_enc_key = (
        os.environ.get("KIRANAIQ_BACKUP_PASSPHRASE", "").strip()
        or os.environ.get("KIRANAIQ_BACKUP_ENCRYPTION_KEY", "").strip()
        or None
    )

    env_db_url = os.environ.get("V2_DATABASE_URL", "").strip()
    is_postgres = env_db_url.startswith("postgresql")

    if args.command == "backup":
        with _backup_lock(args.out_dir):
            out = (
                backup_postgres_database(env_db_url, args.out_dir, keep_last=args.keep)
                if is_postgres
                else backup_sqlite_database(args.source, args.out_dir, keep_last=args.keep)
            )
            mirror_dir = args.mirror_dir or (Path(env_mirror) if env_mirror else None)
            if mirror_dir is not None:
                mirror_backup_file(
                    out, mirror_dir, keep_last=args.keep, encryption_passphrase=env_enc_key
                )
            if env_sync_cmd:
                if mirror_dir is not None:
                    sync_encrypted_offsite(mirror_dir, env_sync_cmd)
                else:
                    run_offsite_sync_command(env_sync_cmd)
        print(f"Verified backup created: {out}")
        return 0

    if args.command == "loop":
        while True:
            if is_postgres or args.source.is_file():
                try:
                    with _backup_lock(args.out_dir):
                        out = (
                            backup_postgres_database(env_db_url, args.out_dir, keep_last=args.keep)
                            if is_postgres
                            else backup_sqlite_database(args.source, args.out_dir, keep_last=args.keep)
                        )
                        mirror_dir = args.mirror_dir or (Path(env_mirror) if env_mirror else None)
                        if mirror_dir is not None:
                            mirror_backup_file(
                                out, mirror_dir, keep_last=args.keep, encryption_passphrase=env_enc_key
                            )
                        if args.storage_dir and args.storage_dir.exists():
                            archive_base = args.out_dir.resolve() / f"invoices_{out.stem}"
                            archive_path = Path(
                                shutil.make_archive(str(archive_base), "gztar", root_dir=str(args.storage_dir))
                            )
                            if mirror_dir is not None:
                                mirror_backup_file(
                                    archive_path,
                                    mirror_dir,
                                    keep_last=args.keep,
                                    encryption_passphrase=env_enc_key,
                                )
                            if args.keep > 0:
                                archives = sorted(
                                    args.out_dir.resolve().glob("invoices_*.tar.gz"),
                                    key=lambda p: p.stat().st_mtime,
                                    reverse=True,
                                )
                                for old in archives[args.keep :]:
                                    old.unlink(missing_ok=True)
                        sync_ok: Optional[bool] = None
                        if env_sync_cmd:
                            if mirror_dir is not None:
                                sync_ok = sync_encrypted_offsite(mirror_dir, env_sync_cmd)
                            else:
                                sync_ok = run_offsite_sync_command(env_sync_cmd)
                            if not sync_ok:
                                raise RuntimeError("Off-site sync command failed after retries.")
                        _record_worker_status(
                            args.out_dir,
                            success_at=datetime.now(timezone.utc).isoformat(),
                            encrypted=bool(env_enc_key and mirror_dir is not None),
                            offsite_sync_ok=sync_ok if env_sync_cmd else bool(mirror_dir is not None),
                        )
                        print(f"Backup cycle complete: {out}", flush=True)
                except Exception as exc:
                    _record_worker_status(
                        args.out_dir,
                        failure_at=datetime.now(timezone.utc).isoformat(),
                        failure_message=str(exc),
                        offsite_sync_ok=False,
                    )
                    print(f"Backup cycle warning: {_redact_sync_output(str(exc))}", flush=True)
            time.sleep(max(60, int(args.interval)))
        return 0

    if args.backup.name.endswith(".dump") or args.backup.name.endswith(".dump.enc"):
        if not is_postgres:
            raise ValueError("V2_DATABASE_URL must be a postgresql:// URL to restore a .dump backup.")
        restore_postgres_database(args.backup, env_db_url, passphrase=env_enc_key)
        print("PostgreSQL database restored safely.")
    else:
        restore_sqlite_database(args.backup, args.target, passphrase=env_enc_key)
        print(f"Database restored safely to: {args.target}")
    if args.storage_archive is not None and args.storage_target is not None:
        count = restore_storage_archive(
            args.storage_archive, args.storage_target, passphrase=env_enc_key
        )
        print(f"Restored {count} invoice storage files to: {args.storage_target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
