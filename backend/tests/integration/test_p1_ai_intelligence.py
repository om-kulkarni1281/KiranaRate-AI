"""Tests for P1: image preprocessing, field-level correction tracking, supplier accuracy, and rescan."""

from __future__ import annotations

import io
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.core.security import hash_password
from app.main import create_app
from app.models import ExtractionFeedback, Invoice, InvoiceLine, InvoiceStatus, Product, Store, Supplier, User
from app.services.image_preprocess import preprocess_invoice_image
from app.services.verification import approve_and_post_invoice


def test_preprocess_invoice_image_normalizes_and_falls_back_safely() -> None:
    # Small/non-image fallback
    raw, mime = preprocess_invoice_image(b"img", "image/png")
    assert raw == b"img" and mime == "image/png"

    pdf_bytes = b"%PDF-1.4 " + b"0" * 100
    raw_pdf, mime_pdf = preprocess_invoice_image(pdf_bytes, "application/pdf")
    assert raw_pdf == pdf_bytes and mime_pdf == "application/pdf"

    # Valid RGBA JPEG/PNG gets normalized to clean RGB PNG
    buf = io.BytesIO()
    Image.new("RGBA", (80, 80), color=(220, 220, 220, 128)).save(buf, format="PNG")
    out_bytes, out_mime = preprocess_invoice_image(buf.getvalue(), "image/png")
    assert out_mime == "image/png"
    with Image.open(io.BytesIO(out_bytes)) as parsed:
        assert parsed.mode == "RGB"
        assert parsed.size == (80, 80)


def test_p1_correction_tracking_supplier_accuracy_and_super_admin_rescan(
    migrated_db_url: str, tmp_path: Path
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage = tmp_path / "storage"
    storage.mkdir(parents=True, exist_ok=True)
    img_path = storage / "bill.png"
    Image.new("RGB", (60, 60), color=(255, 255, 255)).save(img_path, format="PNG")

    with SessionLocal() as db:
        sa = User(
            username="p1_superadmin",
            email="p1_sa@example.com",
            owner_name="SA",
            password_hash=hash_password("SuperPass!123"),
            role="SUPER_ADMIN",
            is_active=True,
        )
        store = Store(name="P1 Kirana", owner_name="P1 Owner", is_active=True)
        db.add_all([sa, store])
        db.flush()

        owner = User(
            username="p1_owner",
            email="p1_owner@example.com",
            owner_name="P1 Owner",
            password_hash=hash_password("OwnerPass!123"),
            role="STORE_OWNER",
            is_active=True,
            store_id=store.id,
        )
        sup = Supplier(store_id=store.id, name="Balaji Wholesale", normalized_name="balaji wholesale")
        prod = Product(
            store_id=store.id,
            sku_code="SALT-1KG",
            name="Tata Salt 1 kg",
            normalized_name="tata salt",
            pack_size_label="1 kg",
            pack_value=Decimal("1.000"),
            pack_unit="kg",
            canonical_unit_key="1 kg",
        )
        db.add_all([owner, sup, prod])
        db.flush()

        # Invoice 1: PENDING_REVIEW with 1 human-edited total & 1 unedited line
        inv1 = Invoice(
            store_id=store.id,
            invoice_uid="p1-inv-1",
            source="WEB",
            image_path="bill.png",
            image_sha256="a" * 64,
            mime_type="image/png",
            file_size_bytes=100,
            status=InvoiceStatus.PENDING_REVIEW,
            supplier_id=sup.id,
            extracted_supplier_name="Balaji Wholesale",
            invoice_number="BW-101",
            invoice_date=date(2026, 12, 1),
            subtotal_paise=25000,
            tax_paise=0,
            total_paise=25000,
            raw_ai_json=json.dumps(
                {
                    "supplier_name": "Balaji Wholesale",
                    "invoice_number": "BW-101",
                    "invoice_date": "2026-12-01",
                    "total_amount": "220.00",  # AI extracted 220, human corrected to 250
                }
            ),
        )
        db.add(inv1)
        db.flush()
        db.add(
            InvoiceLine(
                invoice_id=inv1.id,
                line_number=1,
                raw_product_name="Tata Salt 1 kg",
                raw_quantity=Decimal("10.000"),
                raw_unit="kg",
                raw_line_total_paise=25000,
                product_id=prod.id,
                verified_quantity=Decimal("10.000"),
                verified_unit="kg",
                verified_line_total_paise=25000,
                is_verified=True,
            )
        )

        # Invoice 2: SCAN_FAILED for one-click rescan
        inv2 = Invoice(
            store_id=store.id,
            invoice_uid="p1-inv-2",
            source="WEB",
            image_path="bill.png",
            image_sha256="b" * 64,
            mime_type="image/png",
            file_size_bytes=100,
            status=InvoiceStatus.SCAN_FAILED,
            error_message="Temporary upstream error",
            retry_count=3,
        )
        db.add(inv2)
        db.commit()
        inv1_id, inv2_id = inv1.id, inv2.id

        approve_and_post_invoice(db, invoice_id=inv1_id, user_id=owner.id)
        fb = db.scalar(select(ExtractionFeedback).where(ExtractionFeedback.invoice_id == inv1_id))
        assert fb is not None
        assert fb.total_amount_corrected is True
        assert fb.supplier_corrected is False
        assert float(fb.accuracy_score_pct) == 80.0  # 4 of 5 checks exact

    engine.dispose()

    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-for-p1-ai-intelligence",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage),
        rate_limit_enabled=False,
        notification_sweep_enabled=False,
    )
    app = create_app(custom_settings=settings)
    with TestClient(app) as client:
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "p1_superadmin", "password": "SuperPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert login.status_code == 200
        sa_csrf = login.json()["csrf_token"]

        ai_res = client.get("/api/v1/super-admin/ai-intelligence")
        assert ai_res.status_code == 200
        ai_data = ai_res.json()
        assert ai_data["invoices_tracked"] == 1
        assert ai_data["overall_accuracy_pct"] == 80.0
        assert ai_data["supplier_accuracy"][0]["supplier_label"] == "Balaji Wholesale"
        assert ai_data["supplier_accuracy"][0]["most_corrected_field"] == "total_amount"

        rescan_res = client.post(
            f"/api/v1/super-admin/scans/{inv2_id}/rescan",
            headers={"X-CSRF-Token": sa_csrf},
        )
        assert rescan_res.status_code == 200
        assert rescan_res.json()["queued_count"] == 1
        assert inv2_id in rescan_res.json()["rescanned_ids"]
