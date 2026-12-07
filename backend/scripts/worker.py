"""Dedicated background worker process for KiranaIQ V2 (scans, notifications, metrics flush)."""

from __future__ import annotations

import argparse
import logging
import signal
import time
from pathlib import Path
from typing import Optional

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.database import build_engine, build_session_factory
from app.core.metrics import runtime_metrics
from app.models import Invoice, InvoiceStatus
from app.providers.ai import InvoiceExtractor, build_invoice_extractor
from app.providers.notifications import NotificationProvider, build_notification_provider
from app.services.notification_service import (
    deliver_pending_notifications,
    recover_interrupted_notifications,
)
from app.services.observability_persistence import flush_runtime_metrics_to_db
from app.services.scan_worker import recover_interrupted_scans, scan_invoice_by_id
from app.services.telegram_linking import process_telegram_updates_once

logger = logging.getLogger(__name__)


def run_worker_cycle(
    *,
    session_factory,
    storage_dir: Path,
    extractor: InvoiceExtractor,
    notification_provider: NotificationProvider,
    cfg: Settings,
    max_scans_per_cycle: int = 10,
) -> dict[str, int]:
    """Execute one bounded worker pass: queued scans -> Telegram poll -> notifications -> metrics flush."""
    scanned = 0
    with session_factory() as db:
        queued_ids = list(
            db.scalars(
                select(Invoice.id)
                .where(Invoice.status == InvoiceStatus.QUEUED)
                .order_by(Invoice.created_at.asc(), Invoice.id.asc())
                .limit(max_scans_per_cycle)
            ).all()
        )

    for inv_id in queued_ids:
        scan_invoice_by_id(
            session_factory=session_factory,
            storage_dir=storage_dir,
            extractor=extractor,
            invoice_id=inv_id,
        )
        scanned += 1

    sweep_t0 = time.perf_counter()
    try:
        if cfg.telegram_polling_enabled and cfg.notification_provider.lower() == "telegram":
            try:
                with session_factory() as db:
                    process_telegram_updates_once(
                        db,
                        provider=notification_provider,
                        session_factory=session_factory,
                        storage_dir=storage_dir,
                        extractor=extractor,
                        max_upload_bytes=cfg.max_upload_size_mb * 1024 * 1024,
                    )
                runtime_metrics.record_telegram_poll()
            except Exception as poll_exc:
                runtime_metrics.record_telegram_poll(error=str(poll_exc))
                raise

        deliver_pending_notifications(
            session_factory=session_factory,
            provider=notification_provider,
            cfg=cfg,
        )
        runtime_metrics.record_notification_sweep(duration_ms=(time.perf_counter() - sweep_t0) * 1000.0)
    except Exception as exc:
        runtime_metrics.record_notification_sweep(
            error=str(exc),
            duration_ms=(time.perf_counter() - sweep_t0) * 1000.0,
        )
        logger.warning("Worker notification sweep error: %s", exc)

    with session_factory() as db:
        flush_runtime_metrics_to_db(db)

    return {"scanned": scanned}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run KiranaIQ V2 dedicated background worker.")
    parser.add_argument("--interval", type=int, default=15, help="Poll interval in seconds.")
    parser.add_argument("--once", action="store_true", help="Run a single worker cycle and exit.")
    args = parser.parse_args(argv)

    cfg = get_settings()
    engine = build_engine(cfg.v2_database_url)
    session_factory = build_session_factory(engine)
    extractor = build_invoice_extractor(cfg)
    notification_provider = build_notification_provider(cfg)

    with session_factory() as db:
        recover_interrupted_scans(db)
        recover_interrupted_notifications(db)

    running = True

    def _stop(_signum, _frame) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    try:
        while running:
            run_worker_cycle(
                session_factory=session_factory,
                storage_dir=cfg.storage_path,
                extractor=extractor,
                notification_provider=notification_provider,
                cfg=cfg,
            )
            if args.once:
                break
            time.sleep(max(2, int(args.interval)))
    finally:
        with session_factory() as db:
            flush_runtime_metrics_to_db(db)
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
