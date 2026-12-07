"""Minute-bucket persistence and historical query service for RuntimeMetrics."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.metrics import RuntimeMetrics, runtime_metrics
from app.models import ObservabilityRollup


def _minute_bucket(dt: datetime) -> datetime:
    utc = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return utc.replace(second=0, microsecond=0)


def flush_runtime_metrics_to_db(
    db: Session,
    *,
    metrics: RuntimeMetrics = runtime_metrics,
    retention_days: int = 30,
) -> bool:
    """Persist pending metric deltas into the current UTC minute bucket with bounded retention."""
    delta = metrics.consume_pending_rollup()
    if delta is None:
        return False

    now = datetime.now(timezone.utc)
    bucket = _minute_bucket(now)
    row = db.scalar(select(ObservabilityRollup).where(ObservabilityRollup.bucket_ts == bucket))

    if row is None:
        row = ObservabilityRollup(
            bucket_ts=bucket,
            api_requests=int(delta["api_requests"]),
            api_4xx=int(delta["api_4xx"]),
            api_5xx=int(delta["api_5xx"]),
            api_p50_ms=Decimal(str(delta["api_p50_ms"])),
            api_p95_ms=Decimal(str(delta["api_p95_ms"])),
            ai_calls=int(delta["ai_calls"]),
            ai_succeeded=int(delta["ai_succeeded"]),
            ai_failed=int(delta["ai_failed"]),
            ai_error_categories_json=json.dumps(delta["ai_error_categories"]),
            telegram_polls=int(delta["telegram_polls"]),
            telegram_failures=int(delta["telegram_failures"]),
            worker_runs=int(delta["worker_runs"]),
            worker_failures=int(delta["worker_failures"]),
        )
        db.add(row)
    else:
        row.api_requests += int(delta["api_requests"])
        row.api_4xx += int(delta["api_4xx"])
        row.api_5xx += int(delta["api_5xx"])
        row.api_p50_ms = Decimal(str(delta["api_p50_ms"]))
        row.api_p95_ms = max(Decimal(str(row.api_p95_ms)), Decimal(str(delta["api_p95_ms"])))
        row.ai_calls += int(delta["ai_calls"])
        row.ai_succeeded += int(delta["ai_succeeded"])
        row.ai_failed += int(delta["ai_failed"])

        merged_cats: Dict[str, int] = {}
        if row.ai_error_categories_json:
            try:
                merged_cats = {k: int(v) for k, v in json.loads(row.ai_error_categories_json).items()}
            except Exception:
                merged_cats = {}
        for k, v in dict(delta["ai_error_categories"]).items():
            merged_cats[k] = merged_cats.get(k, 0) + int(v)
        row.ai_error_categories_json = json.dumps(merged_cats)

        row.telegram_polls += int(delta["telegram_polls"])
        row.telegram_failures += int(delta["telegram_failures"])
        row.worker_runs += int(delta["worker_runs"])
        row.worker_failures += int(delta["worker_failures"])

    cutoff = now - timedelta(days=max(1, retention_days))
    db.execute(delete(ObservabilityRollup).where(ObservabilityRollup.bucket_ts < cutoff))
    db.commit()
    return True


def query_observability_history(
    db: Session,
    *,
    range_key: str = "24h",
) -> dict[str, object]:
    norm = (range_key or "24h").strip().lower()
    now = datetime.now(timezone.utc)
    if norm == "30d":
        cutoff = now - timedelta(days=30)
        resolved = "30d"
    elif norm == "7d":
        cutoff = now - timedelta(days=7)
        resolved = "7d"
    else:
        cutoff = now - timedelta(hours=24)
        resolved = "24h"

    rows = list(
        db.scalars(
            select(ObservabilityRollup)
            .where(ObservabilityRollup.bucket_ts >= cutoff)
            .order_by(ObservabilityRollup.bucket_ts.asc())
            .limit(1500)
        ).all()
    )

    points: List[dict[str, object]] = []
    agg_errors: Dict[str, int] = {}
    for r in rows:
        if r.ai_error_categories_json:
            try:
                for k, v in json.loads(r.ai_error_categories_json).items():
                    agg_errors[k] = agg_errors.get(k, 0) + int(v)
            except Exception:
                pass
        ts = r.bucket_ts
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        points.append(
            {
                "bucket_ts": ts.isoformat(),
                "api_requests": r.api_requests,
                "api_4xx": r.api_4xx,
                "api_5xx": r.api_5xx,
                "api_p50_ms": float(r.api_p50_ms),
                "api_p95_ms": float(r.api_p95_ms),
                "ai_calls": r.ai_calls,
                "ai_succeeded": r.ai_succeeded,
                "ai_failed": r.ai_failed,
                "telegram_polls": r.telegram_polls,
                "telegram_failures": r.telegram_failures,
                "worker_runs": r.worker_runs,
                "worker_failures": r.worker_failures,
            }
        )

    return {
        "range_key": resolved,
        "points": points,
        "error_categories_total": agg_errors,
        "has_persisted_data": len(points) > 0,
    }
