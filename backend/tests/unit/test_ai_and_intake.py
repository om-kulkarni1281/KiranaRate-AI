"""Unit and service tests for Phase 3 Milestone 1 (AI extraction, upload validation, scan worker)."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import select

from app.core.database import build_engine, build_session_factory
from app.models import Invoice, InvoiceLine, InvoiceStatus, Product
from app.providers.ai import ExtractionError, GeminiInvoiceExtractor, MockInvoiceExtractor
from app.schemas.invoices import ExtractedInvoiceData, ExtractedLineItemData
from app.services.invoice_intake import detect_valid_image_mime, ingest_invoice_bytes
from app.services.scan_worker import claim_invoice_for_scan, recover_interrupted_scans, scan_invoice_by_id
from app.services.sku_matcher import build_canonical_unit_key


def _make_valid_image_bytes(fmt: str = "PNG", color: tuple[int, int, int] = (240, 240, 240)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (120, 80), color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_detect_valid_image_mime_validation() -> None:
    png_bytes = _make_valid_image_bytes("PNG")
    jpg_bytes = _make_valid_image_bytes("JPEG")

    assert detect_valid_image_mime(png_bytes) == "image/png"
    assert detect_valid_image_mime(jpg_bytes) == "image/jpeg"

    with pytest.raises(HTTPException) as bad_fmt:
        detect_valid_image_mime(b"not an image")
    assert bad_fmt.value.status_code == 422

    # Spoofed JPEG magic bytes with corrupt body must be rejected by Pillow verify()
    with pytest.raises(HTTPException) as corrupt:
        detect_valid_image_mime(b"\xff\xd8\xff\xe0corrupted-payload-bytes")
    assert corrupt.value.status_code == 422

    # Valid WEBP and PDF accepted; truncated or scripted PDF rejected
    assert detect_valid_image_mime(_make_valid_image_bytes("WEBP")) == "image/webp"
    valid_pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    assert detect_valid_image_mime(valid_pdf) == "application/pdf"
    with pytest.raises(HTTPException):
        detect_valid_image_mime(b"%PDF-1.4\ntruncated-without-eof")
    with pytest.raises(HTTPException):
        detect_valid_image_mime(b"%PDF-1.4\n/JavaScript (app.alert(1))\n%%EOF")
    with pytest.raises(HTTPException):
        detect_valid_image_mime(b"%PDF-1.4\n/JS (app.alert(1))\n%%EOF")


def test_mock_and_gemini_extractor_preserve_nulls_and_raw_text(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_ext = MockInvoiceExtractor()
    res = mock_ext.extract(b"img", "image/png")
    assert res.supplier_name == "Shree Ganesh Agencies"
    assert res.tax_amount is None
    assert res.lines[1].discount is None
    assert res.lines[1].product_name == "FORTUNE SUNLITE REF OIL 1L PCH"

    # Gemini extractor with mocked google-genai Client
    payload = ExtractedInvoiceData(
        supplier_name="Metro Cash & Carry",
        invoice_number=None,  # Unreadable on bill -> remains None
        invoice_date=date(2026, 12, 1),
        currency="INR",
        subtotal=Decimal("500.00"),
        tax_amount=None,
        total_amount=Decimal("500.00"),
        lines=[
            ExtractedLineItemData(
                line_number=1,
                product_name="TATA SALT 1KG PKT",
                quantity=Decimal("20"),
                unit="PACK",
                printed_rate=Decimal("25.00"),
                discount=None,
                line_total=Decimal("500.00"),
            )
        ],
    ).model_dump_json()

    class FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text=payload)

    class FakeClient:
        def __init__(self, **_kwargs):
            self.models = FakeModels()

    monkeypatch.setattr("app.providers.ai.gemini.genai.Client", FakeClient)

    gemini_ext = GeminiInvoiceExtractor(api_key="test-key", model="gemini-2.5-flash")
    gemini_res = gemini_ext.extract(_make_valid_image_bytes("PNG"), "image/png")
    assert gemini_res.invoice_number is None
    assert gemini_res.lines[0].discount is None
    assert gemini_res.lines[0].product_name == "TATA SALT 1KG PKT"

    # Gemini REST response_schema rejects additionalProperties (e.g. Dict[str, Any])
    from app.providers.ai.gemini import _GeminiInvoiceSchema
    import json

    assert "additionalProperties" not in json.dumps(_GeminiInvoiceSchema.model_json_schema())


def test_duplicate_sha256_detection_and_rejected_reupload(migrated_db_url: str, tmp_path: Path) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage_dir = tmp_path / "storage" / "invoices"
    img_bytes = _make_valid_image_bytes("PNG")

    with SessionLocal() as db:
        first = ingest_invoice_bytes(db, storage_dir=storage_dir, raw_bytes=img_bytes, mime_type="image/png")
        assert first.status == InvoiceStatus.QUEUED
        assert (storage_dir / first.image_path).exists()

        # Duplicate active image rejected with 409
        with pytest.raises(HTTPException) as dup:
            ingest_invoice_bytes(db, storage_dir=storage_dir, raw_bytes=img_bytes, mime_type="image/png")
        assert dup.value.status_code == 409

        # Once rejected, same image may be re-uploaded cleanly
        first.status = InvoiceStatus.REJECTED
        db.commit()

        second = ingest_invoice_bytes(db, storage_dir=storage_dir, raw_bytes=img_bytes, mime_type="image/png")
        assert second.id != first.id
        assert second.status == InvoiceStatus.QUEUED

    engine.dispose()


def test_scan_worker_retries_never_auto_approves_and_prevents_double_claim(
    migrated_db_url: str,
    tmp_path: Path,
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage_dir = tmp_path / "storage" / "invoices"
    img_bytes = _make_valid_image_bytes("JPEG")

    with SessionLocal() as db:
        db.add(
            Product(
                sku_code="PRL-100G",
                name="Parle-G Gold Biscuits",
                brand="Parle",
                pack_size_label="100g",
                pack_value=Decimal("100"),
                pack_unit="g",
                canonical_unit_key=build_canonical_unit_key(Decimal("100"), "g"),
                is_active=True,
            )
        )
        db.commit()
        inv = ingest_invoice_bytes(db, storage_dir=storage_dir, raw_bytes=img_bytes, mime_type="image/jpeg")
        invoice_id = inv.id

    class FlakyExtractor:
        def __init__(self) -> None:
            self.calls = 0

        def extract(self, image_bytes: bytes, mime_type: str) -> ExtractedInvoiceData:
            self.calls += 1
            if self.calls == 1:
                raise ExtractionError("Transient 429 rate limit", retryable=True)
            return MockInvoiceExtractor().extract(image_bytes, mime_type)

    flaky = FlakyExtractor()
    final_status = scan_invoice_by_id(
        session_factory=SessionLocal,
        storage_dir=storage_dir,
        extractor=flaky,
        invoice_id=invoice_id,
        max_attempts=3,
        retry_delay_seconds=0,
    )
    assert flaky.calls == 2
    assert final_status == InvoiceStatus.PENDING_REVIEW

    with SessionLocal() as db:
        inv_after = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
        assert inv_after is not None
        # AI extraction NEVER auto-approves
        assert inv_after.status == InvoiceStatus.PENDING_REVIEW
        lines = list(db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice_id)).all())
        assert len(lines) == 2
        assert lines[0].is_verified is False
        # First line matched canonical SKU, second line unmatched & discount stays None
        assert lines[0].product_id is not None
        assert lines[1].product_id is None
        assert lines[1].raw_discount_paise is None

        # Attempting to claim an already scanned invoice returns False
        assert claim_invoice_for_scan(db, invoice_id) is False

        # Test failure & recovery path
        inv_after.status = InvoiceStatus.SCANNING
        db.commit()
        assert recover_interrupted_scans(db) == 1

    fail_status = scan_invoice_by_id(
        session_factory=SessionLocal,
        storage_dir=storage_dir,
        extractor=MockInvoiceExtractor(
            raise_error=ExtractionError("C:\\secret\\path failed parse", retryable=False)
        ),
        invoice_id=invoice_id,
        max_attempts=3,
        retry_delay_seconds=0,
    )
    assert fail_status == InvoiceStatus.SCAN_FAILED

    with SessionLocal() as db:
        failed_inv = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
        assert failed_inv is not None
        assert "[redacted-path]" in (failed_inv.error_message or "")

    engine.dispose()
