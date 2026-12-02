"""Bounded in-memory runtime metrics for API latency, Gemini AI, and background workers."""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Optional


class RuntimeMetrics:
    """Thread-safe bounded metrics collector with zero unbounded memory growth."""

    def __init__(self, *, max_samples: int = 500) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._api_latencies_ms: deque[float] = deque(maxlen=max_samples)
        self._total_requests = 0
        self._error_5xx_count = 0

        self._ai_latencies_ms: deque[float] = deque(maxlen=100)
        self._ai_calls_total = 0
        self._ai_calls_succeeded = 0
        self._ai_calls_failed = 0
        self._ai_last_latency_ms: Optional[float] = None
        self._ai_last_error: Optional[str] = None

        self._last_sweep_at: Optional[datetime] = None
        self._last_sweep_error: Optional[str] = None

    def record_http_request(self, duration_ms: float, status_code: int) -> None:
        with self._lock:
            self._total_requests += 1
            if status_code >= 500:
                self._error_5xx_count += 1
            self._api_latencies_ms.append(round(duration_ms, 2))

    def record_ai_call(
        self,
        *,
        duration_ms: float,
        success: bool,
        error_summary: Optional[str] = None,
    ) -> None:
        with self._lock:
            self._ai_calls_total += 1
            rounded = round(duration_ms, 2)
            self._ai_last_latency_ms = rounded
            self._ai_latencies_ms.append(rounded)
            if success:
                self._ai_calls_succeeded += 1
                self._ai_last_error = None
            else:
                self._ai_calls_failed += 1
                self._ai_last_error = (error_summary or "Extraction failed")[:200]

    def record_notification_sweep(self, *, error: Optional[str] = None) -> None:
        with self._lock:
            self._last_sweep_at = datetime.now(timezone.utc)
            self._last_sweep_error = error[:200] if error else None

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            samples = sorted(self._api_latencies_ms)
            n = len(samples)
            avg_ms = round(sum(samples) / n, 2) if n else 0.0
            p95_ms = samples[min(n - 1, int(n * 0.95))] if n else 0.0
            max_ms = samples[-1] if n else 0.0

            ai_samples = list(self._ai_latencies_ms)
            ai_avg = round(sum(ai_samples) / len(ai_samples), 2) if ai_samples else None

            return {
                "uptime_seconds": int(time.monotonic() - self._started_at),
                "api": {
                    "total_requests": self._total_requests,
                    "error_5xx_count": self._error_5xx_count,
                    "avg_ms": avg_ms,
                    "p95_ms": p95_ms,
                    "max_ms": max_ms,
                },
                "ai": {
                    "calls_total": self._ai_calls_total,
                    "calls_succeeded": self._ai_calls_succeeded,
                    "calls_failed": self._ai_calls_failed,
                    "avg_latency_ms": ai_avg,
                    "last_latency_ms": self._ai_last_latency_ms,
                    "last_error": self._ai_last_error,
                },
                "worker": {
                    "last_sweep_at": self._last_sweep_at.isoformat() if self._last_sweep_at else None,
                    "last_sweep_error": self._last_sweep_error,
                },
            }


runtime_metrics = RuntimeMetrics()
