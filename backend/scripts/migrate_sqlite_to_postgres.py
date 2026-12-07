"""Safe SQLite -> PostgreSQL migration and row-count parity verification utility."""

from __future__ import annotations

import argparse
from typing import Any, Dict, List, Optional

from sqlalchemy import MetaData, create_engine, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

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
            d_conn.execute(pg_insert(dst_tbl).values(rows).on_conflict_do_nothing())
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


def verify_full_parity(source_url: str, target_url: str) -> Dict[str, Any]:
    """Compare row counts, integer-paise financial totals, statuses, and tenant ownership."""
    row_parity = verify_row_parity(source_url, target_url)
    src_engine = create_engine(source_url, future=True)
    dst_engine = create_engine(target_url, future=True)
    src_meta = MetaData()
    dst_meta = MetaData()
    src_meta.reflect(bind=src_engine)
    dst_meta.reflect(bind=dst_engine)

    def _collect_metrics(conn, meta: MetaData) -> Dict[str, Any]:
        inv = meta.tables["invoices"]
        inv_line = meta.tables["invoice_lines"]
        purch = meta.tables["purchases"]

        inv_totals = conn.execute(
            select(
                func.coalesce(func.sum(inv.c.subtotal_paise), 0),
                func.coalesce(func.sum(inv.c.tax_paise), 0),
                func.coalesce(func.sum(inv.c.total_paise), 0),
                func.coalesce(func.sum(inv.c.paid_paise), 0),
            )
        ).one()
        line_totals = conn.execute(
            select(
                func.coalesce(func.sum(inv_line.c.raw_line_total_paise), 0),
                func.coalesce(func.sum(inv_line.c.verified_line_total_paise), 0),
            )
        ).one()
        purch_totals = conn.execute(
            select(
                func.coalesce(func.sum(purch.c.net_amount_paise), 0),
                func.coalesce(func.sum(purch.c.normalized_unit_price_paise), 0),
            )
        ).one()
        status_rows = conn.execute(
            select(inv.c.status, func.count()).group_by(inv.c.status)
        ).all()
        store_inv_rows = conn.execute(
            select(inv.c.store_id, func.count()).group_by(inv.c.store_id)
        ).all()
        return {
            "invoice_subtotal_paise": int(inv_totals[0] or 0),
            "invoice_tax_paise": int(inv_totals[1] or 0),
            "invoice_total_paise": int(inv_totals[2] or 0),
            "invoice_paid_paise": int(inv_totals[3] or 0),
            "line_raw_total_paise": int(line_totals[0] or 0),
            "line_verified_total_paise": int(line_totals[1] or 0),
            "purchase_net_paise": int(purch_totals[0] or 0),
            "purchase_unit_paise": int(purch_totals[1] or 0),
            "invoice_statuses": {str(k): int(v) for k, v in status_rows},
            "invoices_by_store": {str(k): int(v) for k, v in store_inv_rows},
        }

    with src_engine.connect() as s_conn, dst_engine.connect() as d_conn:
        src_metrics = _collect_metrics(s_conn, src_meta)
        dst_metrics = _collect_metrics(d_conn, dst_meta)

    src_engine.dispose()
    dst_engine.dispose()
    return {
        "row_parity": row_parity,
        "all_rows_match": all(sc == dc for sc, dc in row_parity.values()),
        "financial_and_tenant_match": src_metrics == dst_metrics,
        "source_metrics": src_metrics,
        "target_metrics": dst_metrics,
    }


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
