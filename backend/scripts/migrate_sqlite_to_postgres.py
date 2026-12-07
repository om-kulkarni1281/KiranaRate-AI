"""Safe SQLite -> PostgreSQL migration and row-count parity verification utility."""

from __future__ import annotations

import argparse
from typing import List, Optional

from sqlalchemy import MetaData, create_engine, func, select, text

TABLE_COPY_ORDER: List[str] = [
    "stores",
    "users",
    "subscription_plans",
    "store_subscriptions",
    "platform_settings",
    "suppliers",
    "products",
    "invoices",
    "invoice_lines",
    "purchases",
    "price_alerts",
    "notification_logs",
    "notification_preferences",
    "telegram_link_tokens",
    "security_audit_logs",
    "extraction_feedback",
    "observability_rollups",
]


def verify_row_parity(source_url: str, target_url: str) -> dict[str, tuple[int, int]]:
    src_engine = create_engine(source_url, future=True)
    dst_engine = create_engine(target_url, future=True)
    src_meta = MetaData()
    dst_meta = MetaData()
    src_meta.reflect(bind=src_engine)
    dst_meta.reflect(bind=dst_engine)

    report: dict[str, tuple[int, int]] = {}
    with src_engine.connect() as s_conn, dst_engine.connect() as d_conn:
        for table_name in TABLE_COPY_ORDER:
            if table_name not in src_meta.tables or table_name not in dst_meta.tables:
                continue
            s_cnt = int(s_conn.scalar(select(func.count()).select_from(src_meta.tables[table_name])) or 0)
            d_cnt = int(d_conn.scalar(select(func.count()).select_from(dst_meta.tables[table_name])) or 0)
            report[table_name] = (s_cnt, d_cnt)

    src_engine.dispose()
    dst_engine.dispose()
    return report


def migrate_sqlite_to_postgres(
    *,
    source_url: str,
    target_url: str,
    dry_run: bool = False,
) -> dict[str, tuple[int, int]]:
    if not target_url.startswith("postgresql"):
        raise ValueError("Target URL must be a PostgreSQL SQLAlchemy URL (postgresql+psycopg://...).")

    src_engine = create_engine(source_url, future=True)
    dst_engine = create_engine(target_url, future=True)
    src_meta = MetaData()
    dst_meta = MetaData()
    src_meta.reflect(bind=src_engine)
    dst_meta.reflect(bind=dst_engine)

    if dry_run:
        return verify_row_parity(source_url, target_url)

    with src_engine.connect() as s_conn, dst_engine.begin() as d_conn:
        for table_name in TABLE_COPY_ORDER:
            if table_name not in src_meta.tables or table_name not in dst_meta.tables:
                continue
            src_tbl = src_meta.tables[table_name]
            dst_tbl = dst_meta.tables[table_name]
            rows = [dict(r._mapping) for r in s_conn.execute(select(src_tbl)).all()]
            if not rows:
                continue
            d_conn.execute(dst_tbl.insert(), rows)
            if "id" in dst_tbl.c:
                d_conn.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table_name}), 1), true)"
                    )
                )

    src_engine.dispose()
    dst_engine.dispose()
    return verify_row_parity(source_url, target_url)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate KiranaIQ SQLite DB to PostgreSQL.")
    parser.add_argument("--source-sqlite", required=True, help="SQLite SQLAlchemy URL")
    parser.add_argument("--target-postgres", required=True, help="PostgreSQL SQLAlchemy URL")
    parser.add_argument("--dry-run", action="store_true", help="Inspect parity without writing.")
    args = parser.parse_args(argv)

    report = migrate_sqlite_to_postgres(
        source_url=args.source_sqlite,
        target_url=args.target_postgres,
        dry_run=args.dry_run,
    )
    for tbl, (sc, dc) in report.items():
        print(f"{tbl}: source={sc}, target={dc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
