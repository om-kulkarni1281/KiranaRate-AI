"""WAL-safe SQLite online backup, integrity check, and restore utility for KiranaIQ V2."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def _verify_sqlite_integrity(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        res = conn.execute("PRAGMA integrity_check;").fetchone()
        if not res or res[0] != "ok":
            raise RuntimeError(f"SQLite integrity check failed for {db_path}: {res}")
    finally:
        conn.close()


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
) -> Path:
    """Copy a verified backup artifact to an off-machine/synced mirror directory with SHA-256."""
    src = backup_file.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {src}")

    mirror_resolved = mirror_dir.resolve()
    mirror_resolved.mkdir(parents=True, exist_ok=True)
    dest = mirror_resolved / src.name
    shutil.copy2(src, dest)

    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    Path(f"{dest}.sha256").write_text(f"{digest}  {dest.name}\n", encoding="utf-8")
    manifest = {
        "latest_file": dest.name,
        "sha256": digest,
        "size_bytes": dest.stat().st_size,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    (mirror_resolved / "latest_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    if keep_last > 0:
        existing = sorted(
            mirror_resolved.glob(f"{src.name.split('_')[0]}_*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        db_files = [
            p
            for p in existing
            if not p.name.endswith(".sha256") and p.name != "latest_manifest.json"
        ]
        for old in db_files[keep_last:]:
            old.unlink(missing_ok=True)
            Path(f"{old}.sha256").unlink(missing_ok=True)

    return dest


def run_offsite_sync_command(sync_cmd: Optional[str]) -> bool:
    """Optionally invoke an operator-configured off-site sync CLI (e.g. rclone) safely."""
    cmd = (sync_cmd or "").strip()
    if not cmd:
        return False
    args = shlex.split(cmd)
    if not args:
        return False
    proc = subprocess.run(args, capture_output=True, text=True, timeout=120, check=False)
    if proc.returncode != 0:
        print(f"Off-site sync warning (rc={proc.returncode}): {proc.stderr.strip()[:200]}", flush=True)
        return False
    print("Off-site sync complete.", flush=True)
    return True


def restore_sqlite_database(backup_file: Path, target_db: Path) -> None:
    """Verify backup integrity and restore into target SQLite database path."""
    src = backup_file.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {src}")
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

    if args.command == "backup":
        out = backup_sqlite_database(args.source, args.out_dir, keep_last=args.keep)
        mirror_dir = args.mirror_dir or (Path(env_mirror) if env_mirror else None)
        if mirror_dir is not None:
            mirror_backup_file(out, mirror_dir, keep_last=args.keep)
        if env_sync_cmd:
            run_offsite_sync_command(env_sync_cmd)
        print(f"Verified backup created: {out}")
        return 0

    if args.command == "loop":
        while True:
            if args.source.is_file():
                out = backup_sqlite_database(args.source, args.out_dir, keep_last=args.keep)
                mirror_dir = args.mirror_dir or (Path(env_mirror) if env_mirror else None)
                if mirror_dir is not None:
                    mirror_backup_file(out, mirror_dir, keep_last=args.keep)
                if args.storage_dir and args.storage_dir.exists():
                    archive_base = args.out_dir.resolve() / f"invoices_{out.stem}"
                    archive_path = Path(
                        shutil.make_archive(str(archive_base), "gztar", root_dir=str(args.storage_dir))
                    )
                    if mirror_dir is not None:
                        mirror_backup_file(archive_path, mirror_dir, keep_last=args.keep)
                    if args.keep > 0:
                        archives = sorted(
                            args.out_dir.resolve().glob("invoices_*.tar.gz"),
                            key=lambda p: p.stat().st_mtime,
                            reverse=True,
                        )
                        for old in archives[args.keep :]:
                            old.unlink(missing_ok=True)
                if env_sync_cmd:
                    run_offsite_sync_command(env_sync_cmd)
                print(f"Backup cycle complete: {out}", flush=True)
            time.sleep(max(60, int(args.interval)))
        return 0

    restore_sqlite_database(args.backup, args.target)
    print(f"Database restored safely to: {args.target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
