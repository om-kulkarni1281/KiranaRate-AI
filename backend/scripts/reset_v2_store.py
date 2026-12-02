"""Safe V2-only store reset CLI for clean onboarding without touching V1 databases or media."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Optional

from scripts.backup_db import backup_sqlite_database

_V1_PROTECTED_NAMES = {"bills.db", "kirana_iq.db", "media", "media_test"}

_V2_TABLES_DELETE_ORDER = (
    "notification_logs",
    "price_alerts",
    "telegram_link_tokens",
    "notification_preferences",
    "purchases",
    "invoice_lines",
    "invoices",
    "products",
    "suppliers",
    "users",
)


def _assert_v2_only_target(db_path: Path, storage_dir: Path) -> None:
    if db_path.name.lower() in _V1_PROTECTED_NAMES:
        raise ValueError(f"Refusing to reset protected V1 database: {db_path}")
    if storage_dir.name.lower() in _V1_PROTECTED_NAMES:
        raise ValueError(f"Refusing to reset protected V1 media directory: {storage_dir}")


def reset_v2_store(
    *,
    db_path: Path,
    storage_dir: Path,
    backup_dir: Optional[Path] = None,
    create_backup: bool = True,
) -> dict[str, object]:
    """Safely wipe V2 operational data and stored invoice images while preserving schema."""
    db_resolved = db_path.resolve()
    storage_resolved = storage_dir.resolve()
    _assert_v2_only_target(db_resolved, storage_resolved)

    backup_file: Optional[Path] = None
    if db_resolved.is_file():
        if create_backup and backup_dir is not None:
            backup_file = backup_sqlite_database(db_resolved, backup_dir, keep_last=14)

        conn = sqlite3.connect(str(db_resolved), timeout=10.0)
        try:
            conn.execute("PRAGMA foreign_keys=ON;")
            existing_tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            }
            for table in _V2_TABLES_DELETE_ORDER:
                if table in existing_tables:
                    conn.execute(f"DELETE FROM {table};")
            if "sqlite_sequence" in existing_tables:
                conn.execute("DELETE FROM sqlite_sequence;")
            conn.commit()
        finally:
            conn.close()

    removed_files = 0
    if storage_resolved.is_dir():
        for entry in storage_resolved.iterdir():
            if entry.is_file():
                entry.unlink(missing_ok=True)
                removed_files += 1

    return {
        "backup_file": str(backup_file) if backup_file else None,
        "removed_files": removed_files,
        "db_reset": db_resolved.is_file(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reset KiranaIQ V2 store data for clean onboarding (never touches V1)."
    )
    parser.add_argument("--db-path", type=Path, default=Path("/app/data/kiranaiq_v2.db"))
    parser.add_argument("--storage-dir", type=Path, default=Path("/app/storage/invoices"))
    parser.add_argument("--backup-dir", type=Path, default=Path("/app/backups"))
    parser.add_argument("--skip-backup", action="store_true")
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required flag to confirm wiping all V2 store records and uploaded invoice files.",
    )
    args = parser.parse_args(argv)

    if not args.confirm:
        print("Aborted: pass --confirm to reset V2 store data.", file=sys.stderr)
        return 2

    res = reset_v2_store(
        db_path=args.db_path,
        storage_dir=args.storage_dir,
        backup_dir=args.backup_dir,
        create_backup=not args.skip_backup,
    )
    print(f"V2 store reset complete: {res}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
