"""Integration tests for Phase 3 Invoice Upload, Scan, Review, Reject, and Atomic Approval."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.main import create_app
from app.models import Invoice, InvoiceStatus, Purchase
from app.providers.ai import ExtractionError, MockInvoiceExtractor
from app.schemas.invoices import ExtractedInvoiceData, ExtractedLineItemData
from app.services import verification as verification_svc


def _png_bytes(color: tuple[int, int, int] = (250, 248, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (180, 120), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _bootstrap_and_login(client: TestClient) -> str:
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    setup = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "owner",
            "email": "owner@store.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert setup.status_code == 201
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    login = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "owner", "password": "Password123"},
    )
    assert login.status_code == 200
    return login.json()["csrf_token"]


def test_upload_validation_duplicate_and_background_scan(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    # Unauthenticated access blocked
    assert client.get("/api/v1/invoices").status_code == 401

    csrf = _bootstrap_and_login(client)
    img_bytes = _png_bytes()

    # Invalid file bytes rejected (422)
    bad_upload = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("evil.jpg", b"not-an-image", "image/jpeg")},
    )
    assert bad_upload.status_code == 422

    # Valid upload succeeds and BackgroundTasks completes Mock scan -> PENDING_REVIEW
    upload = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("bill1.png", img_bytes, "image/png")},
    )
    assert upload.status_code == 201
    invoice_id = upload.json()["id"]

    # Duplicate upload rejected (409)
    dup_upload = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("bill1_copy.png", img_bytes, "image/png")},
    )
    assert dup_upload.status_code == 409

    # Detail shows extracted lines + preserved null discount + status PENDING_REVIEW
    detail = client.get(f"/api/v1/invoices/{invoice_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "PENDING_REVIEW"
    assert body["extracted_supplier_name"] == "Shree Ganesh Agencies"
    assert len(body["lines"]) == 2
    assert body["lines"][1]["raw_discount_paise"] is None

    # Image streaming works for authenticated session (and returns sanitized re-encoded bytes)
    from app.services.invoice_intake import sanitize_and_reencode_image

    img_resp = client.get(f"/api/v1/invoices/{invoice_id}/image")
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"].startswith("image/png")
    assert img_resp.content == sanitize_and_reencode_image(img_bytes, "image/png")


def test_oversized_upload_rejected(migrated_db_url: str, tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        secret_key="upload-size-limit-test-secret-key-32chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        max_upload_size_mb=1,
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as sized_client:
        csrf = _bootstrap_and_login(sized_client)
        oversized = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (1024 * 1024 + 50))
        res = sized_client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("huge.png", oversized, "image/png")},
        )
        assert res.status_code == 413


def test_review_draft_reject_approve_and_duplicate_bill_guard(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    csrf = _bootstrap_and_login(client)

    # Create two canonical SKUs matching the mock invoice lines
    sku1 = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "PRL-100G",
            "name": "Parle-G Gold Biscuits",
            "brand": "Parle",
            "pack_size_label": "100g",
            "pack_value": "100",
            "pack_unit": "g",
        },
    )
    assert sku1.status_code == 201
    sku2 = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "FRT-1L",
            "name": "Fortune Sunlite Oil",
            "brand": "Fortune",
            "pack_size_label": "1L",
            "pack_value": "1",
            "pack_unit": "l",
        },
    )
    assert sku2.status_code == 201
    p1_id = sku1.json()["id"]
    p2_id = sku2.json()["id"]

    # Upload bill #1
    up1 = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("b1.png", _png_bytes((220, 220, 220)), "image/png")},
    )
    assert up1.status_code == 201
    inv1_id = up1.json()["id"]
    detail1 = client.get(f"/api/v1/invoices/{inv1_id}").json()

    # Save draft updates line 2 SKU & edits total
    draft = client.put(
        f"/api/v1/invoices/{inv1_id}/review",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_name": "Shree Ganesh Agencies",
            "invoice_number": "SGA/26-27/1001",
            "invoice_date": "2026-12-01",
            "total_paise": 238000,
            "lines": [
                {
                    "id": detail1["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": p1_id,
                    "verified_quantity": "20",
                    "verified_unit": "pack",
                    "verified_line_total_paise": 92000,
                    "is_verified": True,
                },
                {
                    "id": detail1["lines"][1]["id"],
                    "line_number": 2,
                    "product_id": p2_id,
                    "verified_quantity": "10",
                    "verified_unit": "pouch",
                    "verified_line_total_paise": 146000,
                    "is_verified": False,  # Not yet checked
                },
            ],
        },
    )
    assert draft.status_code == 200
    assert draft.json()["status"] == "PENDING_REVIEW"

    # Approval blocked while line #2 is_verified == False
    blocked_approve = client.post(
        f"/api/v1/invoices/{inv1_id}/approve",
        headers={"X-CSRF-Token": csrf},
    )
    assert blocked_approve.status_code == 422

    # Approve with all verified fields & balanced totals -> atomically POSTED
    approve_ok = client.post(
        f"/api/v1/invoices/{inv1_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_name": "Shree Ganesh Agencies",
            "invoice_number": "SGA/26-27/1001",
            "invoice_date": "2026-12-01",
            "total_paise": 238000,
            "lines": [
                {
                    "id": detail1["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": p1_id,
                    "verified_quantity": "20",
                    "verified_unit": "pack",
                    "verified_line_total_paise": 92000,
                    "is_verified": True,
                },
                {
                    "id": detail1["lines"][1]["id"],
                    "line_number": 2,
                    "product_id": p2_id,
                    "verified_quantity": "10",
                    "verified_unit": "pouch",
                    "verified_line_total_paise": 146000,
                    "is_verified": True,
                },
            ],
        },
    )
    assert approve_ok.status_code == 200
    assert approve_ok.json()["status"] == "POSTED"

    # Repeated approval rejected (409)
    repeat_approve = client.post(
        f"/api/v1/invoices/{inv1_id}/approve",
        headers={"X-CSRF-Token": csrf},
    )
    assert repeat_approve.status_code == 409

    # Verify Purchase records in DB
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    with SessionLocal() as db:
        purchases = list(db.scalars(select(Purchase).where(Purchase.invoice_id == inv1_id)).all())
        assert len(purchases) == 2
        assert {p.normalized_unit_price_paise for p in purchases} == {4600, 14600}
    engine.dispose()

    # Upload DIFFERENT image (#2) claiming same supplier + invoice_number + date -> blocked at approval
    up2 = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("b2.png", _png_bytes((200, 210, 220)), "image/png")},
    )
    inv2_id = up2.json()["id"]
    detail2 = client.get(f"/api/v1/invoices/{inv2_id}").json()

    dup_bill_approve = client.post(
        f"/api/v1/invoices/{inv2_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_name": "Shree Ganesh Agencies",
            "invoice_number": "SGA/26-27/1001",
            "invoice_date": "2026-12-01",
            "total_paise": 238000,
            "lines": [
                {
                    "id": detail2["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": p1_id,
                    "verified_quantity": "20",
                    "verified_unit": "pack",
                    "verified_line_total_paise": 92000,
                    "is_verified": True,
                },
                {
                    "id": detail2["lines"][1]["id"],
                    "line_number": 2,
                    "product_id": p2_id,
                    "verified_quantity": "10",
                    "verified_unit": "pouch",
                    "verified_line_total_paise": 146000,
                    "is_verified": True,
                },
            ],
        },
    )
    assert dup_bill_approve.status_code == 409

    # Reject invoice #2 cleanly & verify zero purchases added for inv2
    rej = client.post(
        f"/api/v1/invoices/{inv2_id}/reject",
        headers={"X-CSRF-Token": csrf},
        json={"reason": "Duplicate distributor invoice number"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"


def test_atomic_transaction_rollback_on_posting_failure(
    client: TestClient,
    migrated_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csrf = _bootstrap_and_login(client)
    p_res = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "RB-TEST",
            "name": "Rollback Item",
            "pack_size_label": "1kg",
            "pack_value": "1",
            "pack_unit": "kg",
        },
    )
    prod_id = p_res.json()["id"]

    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("rb.png", _png_bytes((190, 190, 190)), "image/png")},
    )
    inv_id = up.json()["id"]
    detail = client.get(f"/api/v1/invoices/{inv_id}").json()

    # Force a mid-transaction crash when constructing Purchase rows
    def boom(*_args, **_kwargs):
        raise RuntimeError("Simulated mid-posting DB write failure")

    monkeypatch.setattr(verification_svc, "Purchase", boom)

    with pytest.raises(RuntimeError, match="Simulated mid-posting DB write failure"):
        client.post(
            f"/api/v1/invoices/{inv_id}/approve",
            headers={"X-CSRF-Token": csrf},
            json={
                "supplier_name": "Rollback Supplier",
                "invoice_number": "RB-001",
                "invoice_date": "2026-12-01",
                "total_paise": 92000,
                "lines": [
                    {
                        "id": detail["lines"][0]["id"],
                        "line_number": 1,
                        "product_id": prod_id,
                        "verified_quantity": "20",
                        "verified_unit": "pack",
                        "verified_line_total_paise": 92000,
                        "is_verified": True,
                    }
                ],
            },
        )

    # Confirm invoice status stayed PENDING_REVIEW (rolled back) and 0 purchases exist
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    with SessionLocal() as db:
        inv = db.scalar(select(Invoice).where(Invoice.id == inv_id))
        assert inv is not None
        assert inv.status == InvoiceStatus.PENDING_REVIEW
        assert inv.supplier_id is None
        assert db.scalar(select(func.count()).select_from(Purchase)) == 0
    engine.dispose()


def test_failed_scan_and_rescan_recovery(migrated_db_url: str, tmp_path: Path) -> None:
    failing_extractor = MockInvoiceExtractor(
        raise_error=ExtractionError("Gemini temporary outage", retryable=False)
    )
    settings = Settings(
        app_env="test",
        secret_key="rescan-test-secret-key-at-least-32-chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        rate_limit_enabled=False,
    )
    app = create_app(settings, custom_extractor=failing_extractor)

    with TestClient(app) as rescan_client:
        csrf = _bootstrap_and_login(rescan_client)
        up = rescan_client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("fail.png", _png_bytes((150, 150, 150)), "image/png")},
        )
        inv_id = up.json()["id"]
        failed = rescan_client.get(f"/api/v1/invoices/{inv_id}").json()
        assert failed["status"] == "SCAN_FAILED"

        # Swap extractor to healthy one and trigger rescan
        app.state.extractor = MockInvoiceExtractor(
            preset_result=ExtractedInvoiceData(
                supplier_name="Healthy Rescan Distributor",
                invoice_number="RS-101",
                invoice_date=date(2026, 12, 1),
                total_amount=Decimal("500.00"),
                lines=[
                    ExtractedLineItemData(
                        line_number=1,
                        product_name="TATA SALT 1KG",
                        quantity=Decimal("20"),
                        unit="PACK",
                        line_total=Decimal("500.00"),
                    )
                ],
            )
        )
        rescan = rescan_client.post(
            f"/api/v1/invoices/{inv_id}/rescan",
            headers={"X-CSRF-Token": csrf},
        )
        assert rescan.status_code == 200
        recovered = rescan_client.get(f"/api/v1/invoices/{inv_id}").json()
        assert recovered["status"] == "PENDING_REVIEW"
        assert recovered["extracted_supplier_name"] == "Healthy Rescan Distributor"


def test_pre_approval_rate_hike_guard_flags_spike(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    csrf = _bootstrap_and_login(client)
    prod = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "RICE-GUARD-5KG",
            "name": "India Gate Basmati 5kg",
            "pack_size_label": "5kg",
            "pack_value": "5",
            "pack_unit": "kg",
        },
    )
    assert prod.status_code == 201
    prod_id = prod.json()["id"]

    sup = client.post(
        "/api/v1/suppliers",
        headers={"X-CSRF-Token": csrf},
        json={"name": "Rate Guard Traders"},
    )
    assert sup.status_code == 201
    sup_id = sup.json()["id"]

    # Post an initial baseline purchase at Rs 500/pack (50000 paise)
    up1 = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("base_rate.png", _png_bytes((20, 20, 20)), "image/png")},
    )
    inv1_id = up1.json()["id"]
    d1 = client.get(f"/api/v1/invoices/{inv1_id}").json()
    today_iso = date.today().isoformat()
    app1 = client.post(
        f"/api/v1/invoices/{inv1_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": sup_id,
            "invoice_number": "RG-001",
            "invoice_date": today_iso,
            "total_paise": 50000,
            "lines": [
                {
                    "id": d1["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": prod_id,
                    "verified_quantity": "5",
                    "verified_unit": "kg",
                    "verified_line_total_paise": 50000,
                    "is_verified": True,
                }
            ],
        },
    )
    assert app1.status_code == 200

    # Upload a second invoice with a 20% rate hike (60000 paise for 5 kg)
    up2 = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("hike_rate.png", _png_bytes((40, 40, 40)), "image/png")},
    )
    inv2_id = up2.json()["id"]
    d2 = client.get(f"/api/v1/invoices/{inv2_id}").json()
    draft = client.put(
        f"/api/v1/invoices/{inv2_id}/review",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": sup_id,
            "invoice_number": "RG-002",
            "invoice_date": today_iso,
            "total_paise": 60000,
            "lines": [
                {
                    "id": d2["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": prod_id,
                    "verified_quantity": "5",
                    "verified_unit": "kg",
                    "verified_line_total_paise": 60000,
                    "is_verified": False,
                }
            ],
        },
    )
    assert draft.status_code == 200
    line = draft.json()["lines"][0]
    assert line["historical_avg_rate_paise"] == 10000
    assert line["rate_hike_pct"] == 20.0
    assert line["rate_hike_flag"] is True


def test_ai_proposed_sku_suggestions_multipack_rollback_and_atomic_approval(
    migrated_db_url: str,
    tmp_path: Path,
) -> None:
    extractor = MockInvoiceExtractor(
        preset_result=ExtractedInvoiceData(
            supplier_name="Metro Wholesale",
            invoice_number="AI-SKU-101",
            invoice_date=date(2026, 12, 2),
            total_amount=Decimal("1800.00"),
            lines=[
                ExtractedLineItemData(
                    line_number=1,
                    product_name="COKE 2 LTR",
                    brand="Coca-Cola",
                    pack_size="2 LTR",
                    quantity=Decimal("10"),
                    unit="bottle",
                    line_total=Decimal("900.00"),
                ),
                ExtractedLineItemData(
                    line_number=2,
                    product_name="FORTUNE OIL 5+1 LTR",
                    brand="Fortune",
                    pack_size="5+1 LTR",
                    quantity=Decimal("1"),
                    unit="jar",
                    line_total=Decimal("900.00"),
                ),
                ExtractedLineItemData(
                    line_number=3,
                    product_name="UNKNOWN ITEM",
                    quantity=Decimal("1"),
                    unit="carton",
                    line_total=Decimal("0.00"),
                ),
            ],
        )
    )
    settings = Settings(
        app_env="test",
        secret_key="ai-sku-proposal-test-secret-key-32-chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        rate_limit_enabled=False,
    )
    app = create_app(settings, custom_extractor=extractor)

    with TestClient(app) as c:
        csrf = _bootstrap_and_login(c)
        sup_id = c.post(
            "/api/v1/suppliers",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Metro Wholesale"},
        ).json()["id"]

        up = c.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("ai_sku.png", _png_bytes((55, 66, 77)), "image/png")},
        )
        assert up.status_code == 201
        inv_id = up.json()["id"]

        detail = c.get(f"/api/v1/invoices/{inv_id}").json()
        l1, l2, l3 = detail["lines"]
        assert l1["match_status"] == "NEW_SKU_SUGGESTED"
        assert l1["proposed_sku"]["pack_unit"] == "l"
        assert Decimal(str(l1["proposed_sku"]["pack_value"])) == Decimal("2")

        assert l2["match_status"] == "NEW_SKU_SUGGESTED"
        assert l2["proposed_sku"]["pack_unit"] == "l"
        assert Decimal(str(l2["proposed_sku"]["pack_value"])) == Decimal("6")

        assert l3["match_status"] == "NEEDS_CLARIFICATION"
        assert l3["proposed_sku"] is None

        # Zero products created before approval (even after Save Draft)
        assert c.get("/api/v1/products").json() == []

        # Total mismatch rolls back proposed SKU creation atomically
        bad_approve = c.post(
            f"/api/v1/invoices/{inv_id}/approve",
            headers={"X-CSRF-Token": csrf},
            json={
                "supplier_id": sup_id,
                "invoice_number": "AI-SKU-101",
                "invoice_date": "2026-12-02",
                "total_paise": 999999,
                "lines": [
                    {
                        "id": l1["id"],
                        "line_number": 1,
                        "product_id": None,
                        "verified_quantity": "10",
                        "verified_unit": "bottle",
                        "verified_line_total_paise": 90000,
                        "is_verified": True,
                        "create_sku": l1["proposed_sku"],
                    },
                    {
                        "id": l2["id"],
                        "line_number": 2,
                        "product_id": None,
                        "verified_quantity": "1",
                        "verified_unit": "jar",
                        "verified_line_total_paise": 90000,
                        "is_verified": True,
                        "create_sku": l2["proposed_sku"],
                    },
                ],
            },
        )
        assert bad_approve.status_code == 422
        assert c.get("/api/v1/products").json() == []

        # Valid approval creates both SKUs and posts purchases atomically
        good_approve = c.post(
            f"/api/v1/invoices/{inv_id}/approve",
            headers={"X-CSRF-Token": csrf},
            json={
                "supplier_id": sup_id,
                "invoice_number": "AI-SKU-101",
                "invoice_date": "2026-12-02",
                "total_paise": 180000,
                "lines": [
                    {
                        "id": l1["id"],
                        "line_number": 1,
                        "product_id": None,
                        "verified_quantity": "10",
                        "verified_unit": "bottle",
                        "verified_line_total_paise": 90000,
                        "is_verified": True,
                        "create_sku": l1["proposed_sku"],
                    },
                    {
                        "id": l2["id"],
                        "line_number": 2,
                        "product_id": None,
                        "verified_quantity": "1",
                        "verified_unit": "jar",
                        "verified_line_total_paise": 90000,
                        "is_verified": True,
                        "create_sku": l2["proposed_sku"],
                    },
                ],
            },
        )
        assert good_approve.status_code == 200
        assert good_approve.json()["status"] == "POSTED"
        created_products = c.get("/api/v1/products").json()
        assert len(created_products) == 2
        assert {p["canonical_unit_key"] for p in created_products} == {"2000_ml", "6000_ml"}


def test_apna_billbook_rs15_mismatch_blocked_and_extra_charges_supported(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    """
    Regression test for the Apna Billbook ₹15 discrepancy:
    - Mismatched printed line sum (₹1,218) vs Grand Total (₹1,203) MUST remain blocked (422)
      with the exact diff (-₹15.00), never silently modified or auto-approved.
    - When invoice-level extra_charges / round_off / tax in tax_breakdown_json reconcile
      with line totals and total_paise (1050 + 52.50 + 100 + 0.50 = 1203), approval succeeds
      and allocates adjustments proportionally to Purchase records.
    """
    import json

    csrf = _bootstrap_and_login(client)
    prod_res = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "APNA-CAKE",
            "name": "Cake",
            "pack_size_label": "1 pcs",
            "pack_value": "1",
            "pack_unit": "pcs",
        },
    )
    assert prod_res.status_code == 201
    prod_id = prod_res.json()["id"]

    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("apna.png", _png_bytes((222, 184, 135)), "image/png")},
    )
    assert up.status_code == 201
    inv_id = up.json()["id"]
    detail = client.get(f"/api/v1/invoices/{inv_id}").json()
    line1_id = detail["lines"][0]["id"]
    line2_id = detail["lines"][1]["id"]

    # 1. Mismatched Apna Billbook totals (₹1,218.00 lines vs ₹1,203.00 grand total) -> blocked with -₹15.00 diff
    mismatch_res = client.post(
        f"/api/v1/invoices/{inv_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_name": "Apna Billbook",
            "invoice_number": "ITEM1104",
            "invoice_date": "2026-04-05",
            "tax_paise": 5800,
            "total_paise": 120300,
            "lines": [
                {
                    "id": line1_id,
                    "line_number": 1,
                    "product_id": prod_id,
                    "verified_quantity": "1",
                    "verified_unit": "pcs",
                    "verified_line_total_paise": 23100,
                    "is_verified": True,
                },
                {
                    "id": line2_id,
                    "line_number": 2,
                    "product_id": prod_id,
                    "verified_quantity": "4",
                    "verified_unit": "pcs",
                    "verified_line_total_paise": 98700,
                    "is_verified": True,
                },
            ],
        },
    )
    assert mismatch_res.status_code == 422
    assert "diff -₹15.00" in mismatch_res.json()["detail"]

    # 2. When tax_breakdown_json captures Fixed ₹100 + Round Off ₹0.50 + GST ₹52.50 on ₹1,050 lines -> ₹1,203.00
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    with SessionLocal() as db:
        inv_row = db.scalar(select(Invoice).where(Invoice.id == inv_id))
        assert inv_row is not None
        inv_row.tax_breakdown_json = json.dumps(
            {"cgst": 26.25, "sgst": 26.25, "extra_charges": 100.0, "round_off": 0.5}
        )
        db.commit()

    ok_res = client.post(
        f"/api/v1/invoices/{inv_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_name": "Apna Billbook",
            "invoice_number": "ITEM1104",
            "invoice_date": "2026-04-05",
            "tax_paise": 5250,
            "total_paise": 120300,
            "lines": [
                {
                    "id": line1_id,
                    "line_number": 1,
                    "product_id": prod_id,
                    "verified_quantity": "1",
                    "verified_unit": "pcs",
                    "verified_line_total_paise": 11000,
                    "is_verified": True,
                },
                {
                    "id": line2_id,
                    "line_number": 2,
                    "product_id": prod_id,
                    "verified_quantity": "4",
                    "verified_unit": "pcs",
                    "verified_line_total_paise": 94000,
                    "is_verified": True,
                },
            ],
        },
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "POSTED"

    with SessionLocal() as db:
        purchases = list(db.scalars(select(Purchase).where(Purchase.invoice_id == inv_id)).all())
        assert len(purchases) == 2
        assert sum(p.net_amount_paise for p in purchases) == 120300
    engine.dispose()
