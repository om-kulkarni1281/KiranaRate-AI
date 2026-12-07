"""Bounded in-memory runtime metrics for API latency, Gemini AI, Telegram, and workers."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Dict, Optional

_NUMERIC_SEGMENT_RE = re.compile(r"/\d+(?=/|$)")


def _normalize_endpoint(method: str, path: str) -> str:
    clean_path = _NUMERIC_SEGMENT_RE.sub("/{id}", (path or "/").split("?")[0])
    return f"{method.upper()} {clean_path[:96]}"


def _classify_ai_error(summary: Optional[str]) -> str:
    text = (summary or "").lower()
    if not text:
        return "UNKNOWN"
    if "429" in text or "rate" in text or "quota" in text:
        return "RATE_LIMIT_429"
    if "503" in text or "502" in text or "504" in text or "unavailable" in text:
        return "UPSTREAM_5XX"
    if "timed out" in text or "timeout" in text:
        return "TIMEOUT"
    if "network" in text or "ssl" in text or "connection" in text or "unreadable upstream" in text:
        return "NETWORK_OR_PROXY"
    if "schema" in text or "empty" in text or "unreadable extraction" in text:
        return "MALFORMED_OUTPUT"
    return "UNEXPECTED_ERROR"


class RuntimeMetrics:
    """Thread-safe bounded metrics collector with zero unbounded memory growth."""

    def __init__(self, *, max_samples: int = 500, max_endpoints: int = 64) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._max_endpoints = max_endpoints

        self._api_latencies_ms: deque[float] = deque(maxlen=max_samples)
        self._total_requests = 0
        self._error_4xx_count = 0
        self._error_5xx_count = 0
        self._endpoint_stats: Dict[str, dict[str, float | int]] = {}

        self._ai_latencies_ms: deque[float] = deque(maxlen=100)
        self._ai_calls_total = 0
        self._ai_calls_succeeded = 0
        self._ai_calls_failed = 0
        self._ai_last_latency_ms: Optional[float] = None
        self._ai_last_error: Optional[str] = None
        self._ai_error_categories: Dict[str, int] = defaultdict(int)

        self._last_sweep_at: Optional[datetime] = None
        self._last_sweep_error: Optional[str] = None
        self._last_sweep_duration_ms: Optional[float] = None
        self._sweep_runs_total = 0
        self._sweep_failures_total = 0

        self._telegram_last_poll_at: Optional[datetime] = None
        self._telegram_last_poll_error: Optional[str] = None
        self._telegram_polls_total = 0
        self._telegram_poll_failures = 0

        # Delta counters flushed to observability_rollups
        self._pending_api_requests = 0
        self._pending_api_4xx = 0
        self._pending_api_5xx = 0
        self._pending_api_latencies: deque[float] = deque(maxlen=max_samples)
        self._pending_ai_calls = 0
        self._pending_ai_succeeded = 0
        self._pending_ai_failed = 0
        self._pending_ai_errors: Dict[str, int] = defaultdict(int)
        self._pending_tg_polls = 0
        self._pending_tg_failures = 0
        self._pending_worker_runs = 0
        self._pending_worker_failures = 0

    def record_http_request(
        self,
        duration_ms: float,
        status_code: int,
        *,
        method: Optional[str] = None,
        path: Optional[str] = None,
    ) -> None:
        rounded = round(duration_ms, 2)
        with self._lock:
            self._total_requests += 1
            self._pending_api_requests += 1
            if 400 <= status_code < 500:
                self._error_4xx_count += 1
                self._pending_api_4xx += 1
            elif status_code >= 500:
                self._error_5xx_count += 1
                self._pending_api_5xx += 1
            self._api_latencies_ms.append(rounded)
            self._pending_api_latencies.append(rounded)

            if method and path:
                key = _normalize_endpoint(method, path)
                entry = self._endpoint_stats.get(key)
                if entry is None:
                    if len(self._endpoint_stats) >= self._max_endpoints:
                        # Evict lowest-count endpoint to keep memory bounded
                        victim = min(self._endpoint_stats, key=lambda k: self._endpoint_stats[k]["count"])
                        del self._endpoint_stats[victim]
                    entry = {"count": 0, "errors": 0, "total_ms": 0.0, "max_ms": 0.0}
                    self._endpoint_stats[key] = entry
                entry["count"] = int(entry["count"]) + 1
                if status_code >= 500:
                    entry["errors"] = int(entry["errors"]) + 1
                entry["total_ms"] = float(entry["total_ms"]) + rounded
                if rounded > float(entry["max_ms"]):
                    entry["max_ms"] = rounded

    def record_ai_call(
        self,
        *,
        duration_ms: float,
        success: bool,
        error_summary: Optional[str] = None,
    ) -> None:
        with self._lock:
            self._ai_calls_total += 1
            self._pending_ai_calls += 1
            rounded = round(duration_ms, 2)
            self._ai_last_latency_ms = rounded
            self._ai_latencies_ms.append(rounded)
            if success:
                self._ai_calls_succeeded += 1
                self._pending_ai_succeeded += 1
                self._ai_last_error = None
            else:
                self._ai_calls_failed += 1
                self._pending_ai_failed += 1
                self._ai_last_error = (error_summary or "Extraction failed")[:200]
                cat = _classify_ai_error(error_summary)
                self._ai_error_categories[cat] += 1
                self._pending_ai_errors[cat] += 1

    def record_telegram_poll(self, *, error: Optional[str] = None) -> None:
        with self._lock:
            self._telegram_polls_total += 1
            self._pending_tg_polls += 1
            self._telegram_last_poll_at = datetime.now(timezone.utc)
            if error:
                self._telegram_poll_failures += 1
                self._pending_tg_failures += 1
                self._telegram_last_poll_error = error[:200]
            else:
                self._telegram_last_poll_error = None

    def record_notification_sweep(
        self,
        *,
        error: Optional[str] = None,
        duration_ms: Optional[float] = None,
    ) -> None:
        with self._lock:
            self._sweep_runs_total += 1
            self._pending_worker_runs += 1
            self._last_sweep_at = datetime.now(timezone.utc)
            self._last_sweep_duration_ms = round(duration_ms, 2) if duration_ms is not None else None
            if error:
                self._sweep_failures_total += 1
                self._pending_worker_failures += 1
                self._last_sweep_error = error[:200]
            else:
                self._last_sweep_error = None

    def consume_pending_rollup(self) -> Optional[dict[str, object]]:
        """Atomically snapshot and reset delta counters for minute-bucket DB persistence."""
        with self._lock:
            if (
                self._pending_api_requests == 0
                and self._pending_ai_calls == 0
                and self._pending_tg_polls == 0
                and self._pending_worker_runs == 0
            ):
                return None

            lats = sorted(self._pending_api_latencies)
            n = len(lats)
            p50_ms = lats[min(n - 1, int(n * 0.50))] if n else 0.0
            p95_ms = lats[min(n - 1, int(n * 0.95))] if n else 0.0

            payload = {
                "api_requests": self._pending_api_requests,
                "api_4xx": self._pending_api_4xx,
                "api_5xx": self._pending_api_5xx,
                "api_p50_ms": p50_ms,
                "api_p95_ms": p95_ms,
                "ai_calls": self._pending_ai_calls,
                "ai_succeeded": self._pending_ai_succeeded,
                "ai_failed": self._pending_ai_failed,
                "ai_error_categories": dict(self._pending_ai_errors),
                "telegram_polls": self._pending_tg_polls,
                "telegram_failures": self._pending_tg_failures,
                "worker_runs": self._pending_worker_runs,
                "worker_failures": self._pending_worker_failures,
            }

            self._pending_api_requests = 0
            self._pending_api_4xx = 0
            self._pending_api_5xx = 0
            self._pending_api_latencies.clear()
            self._pending_ai_calls = 0
            self._pending_ai_succeeded = 0
            self._pending_ai_failed = 0
            self._pending_ai_errors.clear()
            self._pending_tg_polls = 0
            self._pending_tg_failures = 0
            self._pending_worker_runs = 0
            self._pending_worker_failures = 0
            return payload

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            samples = sorted(self._api_latencies_ms)
            n = len(samples)
            avg_ms = round(sum(samples) / n, 2) if n else 0.0
            p50_ms = samples[min(n - 1, int(n * 0.50))] if n else 0.0
            p95_ms = samples[min(n - 1, int(n * 0.95))] if n else 0.0
            max_ms = samples[-1] if n else 0.0

            slow_endpoints = sorted(
                [
                    {
                        "endpoint": k,
                        "count": int(v["count"]),
                        "errors": int(v["errors"]),
                        "avg_ms": round(float(v["total_ms"]) / max(1, int(v["count"])), 2),
                        "max_ms": round(float(v["max_ms"]), 2),
                    }
                    for k, v in self._endpoint_stats.items()
                ],
                key=lambda item: (float(item["avg_ms"]), int(item["count"])),
                reverse=True,
            )[:8]

            ai_samples = list(self._ai_latencies_ms)
            ai_avg = round(sum(ai_samples) / len(ai_samples), 2) if ai_samples else None

            return {
                "uptime_seconds": int(time.monotonic() - self._started_at),
                "api": {
                    "total_requests": self._total_requests,
                    "error_4xx_count": self._error_4xx_count,
                    "error_5xx_count": self._error_5xx_count,
                    "avg_ms": avg_ms,
                    "p50_ms": p50_ms,
                    "p95_ms": p95_ms,
                    "max_ms": max_ms,
                    "slow_endpoints": slow_endpoints,
                },
                "ai": {
                    "calls_total": self._ai_calls_total,
                    "calls_succeeded": self._ai_calls_succeeded,
                    "calls_failed": self._ai_calls_failed,
                    "avg_latency_ms": ai_avg,
                    "last_latency_ms": self._ai_last_latency_ms,
                    "last_error": self._ai_last_error,
                    "error_categories": dict(self._ai_error_categories),
                },
                "telegram": {
                    "polls_total": self._telegram_polls_total,
                    "poll_failures": self._telegram_poll_failures,
                    "last_poll_at": (
                        self._telegram_last_poll_at.isoformat() if self._telegram_last_poll_at else None
                    ),
                    "last_poll_error": self._telegram_last_poll_error,
                },
                "worker": {
                    "runs_total": self._sweep_runs_total,
                    "failures_total": self._sweep_failures_total,
                    "last_sweep_duration_ms": self._last_sweep_duration_ms,
                    "last_sweep_at": self._last_sweep_at.isoformat() if self._last_sweep_at else None,
                    "last_sweep_error": self._last_sweep_error,
                },
            }


runtime_metrics = RuntimeMetrics()
