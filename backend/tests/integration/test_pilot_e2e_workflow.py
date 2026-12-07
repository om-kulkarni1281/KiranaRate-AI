"""End-to-end pilot & business workflow validation across intake, review, ledger, Khata, exports, and RBAC."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter

from app.core.database import build_engine, build_session_factory
from app.models import User
from app.services.image_preprocess import preprocess_invoice_image


def _make_bill_png(color: str = "white", blur: bool = False) -> bytes:
    img = Image.new("RGB", (600, 320), color)
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "METRO TRADERS\nTata Salt 1kg x 10 = 220.00", fill="black")
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(radius=1.5))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_mobile_jpeg() -> bytes:
    img = Image.new("RGB", (800, 600), (245, 245, 240))
    draw = ImageDraw.Draw(img)
    draw.text((30, 30), "MOBILE PHOTO BILL\nFortune Oil 1L x 2 = 270.00", fill=(20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _make_multipage_pdf() -> bytes:
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Count 2/Kids[3 0 R 4 0 R]>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 400]>>endobj\n"
        b"4 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 400]>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF\n"
    )


def _csrf(client: TestClient) -> str:
    res = client.get("/api/v1/auth/status")
    assert res.status_code == 200
    return res.json()["csrf_token"]


def test_pilot_image_preprocessing_variants() -> None:
    clear_bytes, clear_mime = preprocess_invoice_image(_make_bill_png(), "image/png")
    assert clear_mime == "image/png"
    assert clear_bytes.startswith(b"\x89PNG")

    mobile_bytes, mobile_mime = preprocess_invoice_image(_make_mobile_jpeg(), "image/jpeg")
    assert mobile_mime == "image/png"
    assert mobile_bytes.startswith(b"\x89PNG")

    lowlight_bytes, lowlight_mime = preprocess_invoice_image(
        _make_bill_png(color="#444444", blur=True), "image/png"
    )
    assert lowlight_mime == "image/png"
    assert len(lowlight_bytes) > 64

    pdf_raw = _make_multipage_pdf()
    pdf_out, pdf_mime = preprocess_invoice_image(pdf_raw, "application/pdf")
    assert pdf_mime == "application/pdf"
    assert pdf_out == pdf_raw


def test_pilot_end_to_end_business_workflow_reconciliation_and_rbac(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    # 1. Bootstrap Super Admin (first admin) & Register isolated Pilot Store Owner
    csrf = _csrf(client)
    assert (
        client.post(
            "/api/v1/auth/setup",
            headers={"X-CSRF-Token": csrf},
            json={
                "username": "pilot_sa",
                "email": "pilotsa@kiranaiq.in",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        ).status_code
        == 201
    )

    csrf = _csrf(client)
    reg = client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={
            "store_name": "Pilot Kirana Store",
            "owner_name": "Pilot Owner",
            "email": "pilotowner@kiranaiq.in",
            "username": "pilot_owner",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert reg.status_code == 201

    csrf = _csrf(client)
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"identifier": "pilot_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )

    # 2. Upload validation: invalid file rejected, valid PNG + PDF accepted and NEVER auto-approved
    csrf = _csrf(client)
    bad_up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("virus.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_up.status_code == 422

    bill_png = _make_bill_png()
    csrf = _csrf(client)
    up_png = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("pilot_bill.png", bill_png, "image/png")},
    )
    assert up_png.status_code == 201
    inv_id = up_png.json()["id"]
    assert up_png.json()["status"] in ("QUEUED", "PENDING_REVIEW")

    # Duplicate upload guard (same SHA-256)
    csrf = _csrf(client)
    dup_up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("pilot_bill_dup.png", bill_png, "image/png")},
    )
    assert dup_up.status_code == 409

    # Multi-page PDF upload accepted
    csrf = _csrf(client)
    up_pdf = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("pilot_bill.pdf", _make_multipage_pdf(), "application/pdf")},
    )
    assert up_pdf.status_code == 201

    # Confirm invoice never auto-approves & new SKU is not created before explicit approval
    detail = client.get(f"/api/v1/invoices/{inv_id}").json()
    assert detail["status"] == "PENDING_REVIEW"
    assert client.get("/api/v1/products").json() == []

    # 3. Create supplier with GSTIN & credit days, save draft, then Approve & Post with create_sku
    csrf = _csrf(client)
    sup = client.post(
        "/api/v1/suppliers",
        headers={"X-CSRF-Token": csrf},
        json={"name": "Pilot Metro Traders", "gstin": "27AABCU9603R1ZM", "credit_days": 15},
    )
    assert sup.status_code == 201
    sup_id = sup.json()["id"]

    line_id = detail["lines"][0]["id"]
    csrf = _csrf(client)
    draft_res = client.put(
        f"/api/v1/invoices/{inv_id}/review",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": sup_id,
            "invoice_number": "INV-PLT-101",
            "invoice_date": date.today().isoformat(),
            "subtotal_paise": 22000,
            "tax_paise": 1100,
            "total_paise": 23100,
            "lines": [
                {
                    "id": line_id,
                    "line_number": 1,
                    "product_id": None,
                    "verified_quantity": "10",
                    "verified_unit": "kg",
                    "verified_line_total_paise": 22000,
                    "is_verified": False,
                }
            ],
        },
    )
    assert draft_res.status_code == 200
    assert draft_res.json()["status"] == "PENDING_REVIEW"
    assert client.get("/api/v1/products").json() == []

    csrf = _csrf(client)
    approve_res = client.post(
        f"/api/v1/invoices/{inv_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": sup_id,
            "invoice_number": "INV-PLT-101",
            "invoice_date": date.today().isoformat(),
            "subtotal_paise": 22000,
            "tax_paise": 1100,
            "total_paise": 23100,
            "lines": [
                {
                    "id": line_id,
                    "line_number": 1,
                    "verified_quantity": "10",
                    "verified_unit": "kg",
                    "verified_line_total_paise": 22000,
                    "is_verified": True,
                    "create_sku": {
                        "name": "Pilot Tata Salt",
                        "pack_size_label": "1kg",
                        "pack_value": "1",
                        "pack_unit": "kg",
                    },
                }
            ],
        },
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "POSTED"

    # Verify new SKU was created only after explicit approval & appears in ledger + overview
    products = client.get("/api/v1/products").json()
    assert len(products) == 1
    assert products[0]["name"] == "Pilot Tata Salt"

    purchases = client.get("/api/v1/purchases").json()
    assert purchases["total"] == 1
    assert purchases["items"][0]["net_amount_paise"] == 23100

    # 4. Khata payment lifecycle (PARTIAL -> PAID), aging, exports, digest & reorder
    csrf = _csrf(client)
    khata_partial = client.post(
        f"/api/v1/invoices/{inv_id}/payment",
        headers={"X-CSRF-Token": csrf},
        json={"paid_paise": 10000, "payment_note": "UPI part 1"},
    )
    assert khata_partial.status_code == 200
    assert khata_partial.json()["paid_paise"] == 10000

    aging = client.get("/api/v1/suppliers/khata-aging").json()
    assert aging["total_outstanding_paise"] == 13100

    gst_csv = client.get("/api/v1/purchases/export/gst.csv")
    assert gst_csv.status_code == 200
    assert "INV-PLT-101" in gst_csv.text
    assert "27AABCU9603R1ZM" in gst_csv.text

    tally_xml = client.get("/api/v1/purchases/export/tally.xml")
    assert tally_xml.status_code == 200
    assert "<VOUCHER" in tally_xml.text
    assert "INV-PLT-101" in tally_xml.text

    assert client.get("/api/v1/intelligence/weekly-digest").status_code == 200
    assert client.get("/api/v1/intelligence/reorder-recommendations").status_code == 200
    assert client.get("/api/v1/intelligence/purchase-orders").status_code == 200

    # 5. Staff RBAC & Super Admin session invalidation
    csrf = _csrf(client)
    staff_res = client.post(
        "/api/v1/auth/staff",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "pilot_staff",
            "email": "pilotstaff@kiranaiq.in",
            "full_name": "Pilot Clerk",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert staff_res.status_code == 201
    staff_id = staff_res.json()["id"]

    csrf = _csrf(client)
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"identifier": "pilot_staff", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    # Staff can view invoices/products, but is blocked from Super Admin & staff management
    assert client.get("/api/v1/invoices").status_code == 200
    assert client.get("/api/v1/super-admin/overview").status_code == 403
    assert client.get("/api/v1/auth/staff").status_code == 403

    # Promote pilot_sa to SUPER_ADMIN (public setup/register never grants SUPER_ADMIN)
    eng = build_engine(migrated_db_url)
    fac = build_session_factory(eng)
    with fac() as db:
        sa = db.query(User).filter(User.username == "pilot_sa").one()
        sa.role = "SUPER_ADMIN"
        sa.store_id = None
        db.commit()
    eng.dispose()

    # Login as Super Admin and verify session invalidation / audit logs
    csrf = _csrf(client)
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"identifier": "pilot_sa", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    csrf = _csrf(client)
    fl_res = client.post(
        f"/api/v1/super-admin/accounts/{staff_id}/force-logout",
        headers={"X-CSRF-Token": csrf},
    )
    assert fl_res.status_code == 200
    logs = client.get("/api/v1/super-admin/audit-logs").json()
    assert logs["total"] >= 1
