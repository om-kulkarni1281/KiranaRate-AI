"""Unit and worker-level reliability tests for GeminiInvoiceExtractor & scan_worker retries."""

from __future__ import annotations

import io
import json
import ssl
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors
from PIL import Image
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.models import Invoice, InvoiceLine, InvoiceStatus, Product, Purchase
from app.providers.ai.base import ExtractionError
from app.providers.ai.gemini import GeminiInvoiceExtractor
from app.services.invoice_intake import ingest_invoice_bytes
from app.services.scan_worker import _compute_retry_sleep, sanitize_scan_error, scan_invoice_by_id


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color=(240, 240, 240)).save(buf, format="PNG")
    return buf.getvalue()


def test_gemini_extractor_error_classification_and_retry_after() -> None:
    ext = GeminiInvoiceExtractor(api_key="test-fake-key-for-unit-test", model="gemini-2.5-flash")

    # 1. Success response
    ok_payload = json.dumps(
        {
            "supplier_name": "Balaji Wholesale",
            "invoice_number": "BW-101",
            "invoice_date": "2026-12-05",
            "currency": "INR",
            "subtotal": "220.00",
            "tax_amount": "0.00",
            "total_amount": "220.00",
            "lines": [
                {
                    "line_number": 1,
                    "product_name": "Tata Salt 1 kg",
                    "quantity": "10",
                    "unit": "kg",
                    "line_total": "220.00",
                }
            ],
        }
    )
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(text=ok_payload))
    )
    parsed = ext.extract(b"img", "image/png")
    assert parsed.supplier_name == "Balaji Wholesale"
    assert len(parsed.lines) == 1

    # 2. 503 temporary upstream error -> retryable=True
    err_503 = errors.APIError(503, {"error": {"message": "Service unavailable", "status": "UNAVAILABLE"}})
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(err_503))
    )
    with pytest.raises(ExtractionError) as exc_503:
        ext.extract(b"img", "image/png")
    assert exc_503.value.retryable is True
    assert exc_503.value.status_code == 503

    # 3. 429 rate limit with Retry-After header -> retryable=True + retry_after_seconds=2.5
    resp_429 = httpx.Response(429, headers={"Retry-After": "2.5"})
    err_429 = errors.APIError(429, {"error": {"message": "Rate limited"}}, response=resp_429)
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(err_429))
    )
    with pytest.raises(ExtractionError) as exc_429:
        ext.extract(b"img", "image/png")
    assert exc_429.value.retryable is True
    assert exc_429.value.status_code == 429
    assert exc_429.value.retry_after_seconds == 2.5

    # 4. 400 permanent error -> retryable=False
    err_400 = errors.APIError(400, {"error": {"message": "Invalid argument"}})
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(err_400))
    )
    with pytest.raises(ExtractionError) as exc_400:
        ext.extract(b"img", "image/png")
    assert exc_400.value.retryable is False
    assert exc_400.value.status_code == 400

    # 5. Timeout -> retryable=True
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(httpx.ReadTimeout("timed out")))
    )
    with pytest.raises(ExtractionError) as exc_to:
        ext.extract(b"img", "image/png")
    assert exc_to.value.retryable is True
    assert "timed out" in str(exc_to.value).lower()

    # 6. Malformed JSON -> retryable=False
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(text="{not-valid-json"))
    )
    with pytest.raises(ExtractionError) as exc_bad:
        ext.extract(b"img", "image/png")
    assert exc_bad.value.retryable is False


def test_gemini_extractor_handles_unknown_api_response_ssl_and_unexpected_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ext = GeminiInvoiceExtractor(api_key="test-fake-key-for-unit-test", model="gemini-2.5-flash")

    # 1. UnknownApiResponseError (inherits from ValueError, not APIError) -> retryable=True
    err_unknown = errors.UnknownApiResponseError("<html>502 Bad Gateway</html>")
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(err_unknown))
    )
    with pytest.raises(ExtractionError) as exc_unknown:
        ext.extract(b"img", "image/png")
    assert exc_unknown.value.retryable is True
    assert "unreadable response" in str(exc_unknown.value).lower()

    # 2. SSL / OSError network failure -> retryable=True with exception type
    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(ssl.SSLError("TLS handshake failed")))
    )
    with pytest.raises(ExtractionError) as exc_ssl:
        ext.extract(b"img", "image/png")
    assert exc_ssl.value.retryable is True
    assert "SSLError" in str(exc_ssl.value)

    # 3. Unexpected RuntimeError -> retryable=True, includes type name, logs stack trace, redacts secrets
    logged_errors: list[str] = []
    monkeypatch.setattr(
        "app.providers.ai.gemini.logger.error",
        lambda msg, *args: logged_errors.append(msg % args if args else msg),
    )
    ext._client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kw: (_ for _ in ()).throw(
                RuntimeError("boom ?key=AIzaSyDummySecretKey123456789012345")
            )
        )
    )
    with pytest.raises(ExtractionError) as exc_unexpected:
        ext.extract(b"img", "image/png")
    assert exc_unexpected.value.retryable is True
    assert "RuntimeError" in str(exc_unexpected.value)
    assert len(logged_errors) == 1
    assert "AIzaSyDummySecretKey" not in logged_errors[0]
    assert "[redacted-key]" in logged_errors[0]

    # 4. response.text raising ValueError (blocked/empty candidates) -> retryable=False
    class _BlockedResponse:
        @property
        def text(self) -> str:
            raise ValueError("No text candidates returned")

    ext._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: _BlockedResponse())
    )
    with pytest.raises(ExtractionError) as exc_blocked:
        ext.extract(b"img", "image/png")
    assert exc_blocked.value.retryable is False


def test_backoff_and_secret_redaction() -> None:
    d1 = _compute_retry_sleep(attempt=1, base_delay_seconds=1.0, max_delay_seconds=10.0)
    d2 = _compute_retry_sleep(attempt=2, base_delay_seconds=1.0, max_delay_seconds=10.0)
    assert 1.0 <= d1 <= 1.25
    assert 2.0 <= d2 <= 2.5
    capped = _compute_retry_sleep(attempt=3, base_delay_seconds=1.0, max_delay_seconds=5.0, retry_after_seconds=99.0)
    assert capped == 5.0

    scrubbed = sanitize_scan_error("GET https://example.com?key=AIzaSyDummySecretKey123456789012345 failed")
    assert "AIzaSy" not in scrubbed
    assert "[redacted-key]" in scrubbed


def test_scan_worker_retries_503_recovers_and_handles_exhaustion_safely(
    migrated_db_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr("app.services.scan_worker.time.sleep", lambda s: sleeps.append(s))

    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage = tmp_path / "storage"

    with SessionLocal() as db:
        inv = ingest_invoice_bytes(
            db,
            storage_dir=storage,
            raw_bytes=_png_bytes(),
            mime_type="image/png",
        )
        inv_id = inv.id

    # Attempt 1: 503, Attempt 2: 429 with Retry-After=1.2, Attempt 3: Success
    ext = GeminiInvoiceExtractor(api_key="test-fake-key", model="gemini-2.5-flash")
    calls = {"n": 0}
    ok_payload = json.dumps(
        {
            "supplier_name": "Metro Wholesale",
            "invoice_number": "MW-77",
            "total_amount": "100.00",
            "lines": [
                {
                    "line_number": 1,
                    "product_name": "Tata Salt 1 kg",
                    "quantity": "5",
                    "unit": "kg",
                    "line_total": "100.00",
                }
            ],
        }
    )

    def _flaky_generate(**kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise errors.APIError(503, {"error": {"message": "Unavailable"}})
        if calls["n"] == 2:
            raise errors.APIError(
                429,
                {"error": {"message": "Quota"}},
                response=httpx.Response(429, headers={"Retry-After": "1.2"}),
            )
        return SimpleNamespace(text=ok_payload)

    ext._client = SimpleNamespace(models=SimpleNamespace(generate_content=_flaky_generate))

    status_out = scan_invoice_by_id(
        session_factory=SessionLocal,
        storage_dir=storage,
        extractor=ext,
        invoice_id=inv_id,
        max_attempts=3,
        retry_delay_seconds=0.5,
        max_retry_delay_seconds=10.0,
    )
    assert status_out == InvoiceStatus.PENDING_REVIEW
    assert calls["n"] == 3
    assert len(sleeps) == 2
    assert sleeps[1] == 1.2

    with SessionLocal() as db:
        db_inv = db.scalar(select(Invoice).where(Invoice.id == inv_id))
        assert db_inv is not None
        assert db_inv.status == InvoiceStatus.PENDING_REVIEW
        assert db.scalar(select(func.count()).select_from(InvoiceLine).where(InvoiceLine.invoice_id == inv_id)) == 1
        assert db.scalar(select(func.count()).select_from(Purchase)) == 0
        assert db.scalar(select(func.count()).select_from(Product)) == 0

    # Exhausted 503 retries on a second invoice -> SCAN_FAILED, zero lines/purchases
    with SessionLocal() as db:
        buf = io.BytesIO()
        Image.new("RGB", (60, 60), color=(10, 20, 30)).save(buf, format="PNG")
        inv2 = ingest_invoice_bytes(db, storage_dir=storage, raw_bytes=buf.getvalue(), mime_type="image/png")
        inv2_id = inv2.id

    ext._client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kw: (_ for _ in ()).throw(errors.APIError(503, {"error": {"message": "Down"}}))
        )
    )
    status_fail = scan_invoice_by_id(
        session_factory=SessionLocal,
        storage_dir=storage,
        extractor=ext,
        invoice_id=inv2_id,
        max_attempts=3,
        retry_delay_seconds=0.1,
    )
    assert status_fail == InvoiceStatus.SCAN_FAILED
    with SessionLocal() as db:
        db_inv2 = db.scalar(select(Invoice).where(Invoice.id == inv2_id))
        assert db_inv2 is not None
        assert db_inv2.status == InvoiceStatus.SCAN_FAILED
        assert db_inv2.retry_count == 3
        assert "503" in (db_inv2.error_message or "")
        assert db.scalar(select(func.count()).select_from(InvoiceLine).where(InvoiceLine.invoice_id == inv2_id)) == 0
    engine.dispose()
