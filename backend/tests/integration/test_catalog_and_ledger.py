"""Integration tests for Products, Suppliers, Raw Mapping, and Purchase Ledger CSV APIs."""

from __future__ import annotations

import csv
import io

from fastapi.testclient import TestClient
from PIL import Image


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (100, 80), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _bootstrap_login(client: TestClient) -> str:
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "owner",
            "email": "owner@store.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    login = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "owner", "password": "Password123"},
    )
    return login.json()["csrf_token"]


def test_products_duplicate_prevention_editing_and_raw_mapping(client: TestClient) -> None:
    csrf = _bootstrap_login(client)

    p1 = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Tata Salt Iodized",
            "brand": "Tata",
            "category": "Staples",
            "pack_size_label": "1kg",
            "pack_value": "1",
            "pack_unit": "kg",
        },
    )
    assert p1.status_code == 201
    p1_data = p1.json()
    assert p1_data["canonical_unit_key"] == "1000_g"
    assert p1_data["category"] == "Staples"

    # Duplicate product with equivalent pack basis (1000 g == 1 kg) blocked with 409
    dup = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "tata salt iodized",
            "pack_size_label": "1000g",
            "pack_value": "1000",
            "pack_unit": "g",
        },
    )
    assert dup.status_code == 409

    # Edit product category and name
    upd = client.patch(
        f"/api/v1/products/{p1_data['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"category": "Salt & Spices", "brand": "Tata Consumer"},
    )
    assert upd.status_code == 200
    assert upd.json()["category"] == "Salt & Spices"

    # Upload invoice with unmatched raw lines and map via /products/{id}/map-lines
    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("map.png", _png_bytes((120, 130, 140)), "image/png")},
    )
    assert up.status_code == 201

    unmapped = client.get("/api/v1/products/unmapped-lines").json()
    assert len(unmapped) == 2

    mapped = client.post(
        f"/api/v1/products/{p1_data['id']}/map-lines",
        headers={"X-CSRF-Token": csrf},
        json={"line_ids": [unmapped[0]["line_id"]]},
    )
    assert mapped.status_code == 200
    assert mapped.json()["mapped_count"] == 1


def test_suppliers_ledger_pagination_and_csv_export(client: TestClient) -> None:
    csrf = _bootstrap_login(client)

    prod1 = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "PRL-100G",
            "name": "Parle-G Gold",
            "category": "Biscuits",
            "pack_size_label": "100g",
            "pack_value": "100",
            "pack_unit": "g",
        },
    ).json()
    prod2 = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "FRT-1L",
            "name": "Fortune Sunlite Oil",
            "category": "Edible Oil",
            "pack_size_label": "1L",
            "pack_value": "1",
            "pack_unit": "l",
        },
    ).json()

    sup = client.post(
        "/api/v1/suppliers",
        headers={"X-CSRF-Token": csrf},
        json={"name": "=Shree Ganesh Agencies", "phone": "9876543210"},
    ).json()

    # Edit supplier phone
    sup_upd = client.patch(
        f"/api/v1/suppliers/{sup['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"gstin": "27AABCS1429B1Z5"},
    )
    assert sup_upd.status_code == 200
    assert sup_upd.json()["gstin"] == "27AABCS1429B1Z5"

    # Upload and approve invoice (with 1 pack line + 1 carton ambiguous line)
    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("inv.png", _png_bytes((210, 220, 230)), "image/png")},
    ).json()
    detail = client.get(f"/api/v1/invoices/{up['id']}").json()

    approve = client.post(
        f"/api/v1/invoices/{up['id']}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": sup["id"],
            "invoice_number": "SGA-401",
            "invoice_date": "2026-12-01",
            "total_paise": 238000,
            "lines": [
                {
                    "id": detail["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": prod1["id"],
                    "verified_quantity": "20",
                    "verified_unit": "pack",
                    "verified_line_total_paise": 92000,
                    "is_verified": True,
                },
                {
                    "id": detail["lines"][1]["id"],
                    "line_number": 2,
                    "product_id": prod2["id"],
                    "verified_quantity": "1",
                    "verified_unit": "carton",
                    "verified_line_total_paise": 146000,
                    "is_verified": True,
                },
            ],
        },
    )
    assert approve.status_code == 200

    # Supplier detail includes stats & history
    sup_det = client.get(f"/api/v1/suppliers/{sup['id']}").json()
    assert sup_det["verified_invoices_count"] == 1
    assert sup_det["total_spend_paise"] == 238000
    assert len(sup_det["recent_purchases"]) == 2

    # Ledger pagination & comparable_only filter
    all_ledger = client.get("/api/v1/purchases?limit=1&offset=0").json()
    assert all_ledger["total"] == 2
    assert all_ledger["total_net_amount_paise"] == 238000
    assert len(all_ledger["items"]) == 1

    comp_ledger = client.get("/api/v1/purchases?comparable_only=true").json()
    assert comp_ledger["total"] == 1
    assert comp_ledger["items"][0]["product_sku"] == "PRL-100G"

    # CSV export matches exact values & sanitizes leading '=' formula character
    csv_res = client.get("/api/v1/purchases/export/csv")
    assert csv_res.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_res.text)))
    assert len(rows) == 3
    supplier_cells = {r[4] for r in rows[1:]}
    assert supplier_cells == {"'=Shree Ganesh Agencies"}


def test_supplier_credit_days_and_invoice_khata_payments(client: TestClient) -> None:
    csrf = _bootstrap_login(client)

    prod = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "DAL-1KG",
            "name": "Toor Dal",
            "pack_size_label": "1kg",
            "pack_value": "1",
            "pack_unit": "kg",
        },
    ).json()
    sup = client.post(
        "/api/v1/suppliers",
        headers={"X-CSRF-Token": csrf},
        json={"name": "Khata Traders", "credit_days": 15},
    ).json()
    assert sup["credit_days"] == 15

    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("khata.png", _png_bytes((50, 60, 70)), "image/png")},
    ).json()
    detail = client.get(f"/api/v1/invoices/{up['id']}").json()

    app_res = client.post(
        f"/api/v1/invoices/{up['id']}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": sup["id"],
            "invoice_number": "KHT-01",
            "invoice_date": "2026-12-01",
            "total_paise": 130000,
            "lines": [
                {
                    "id": detail["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": prod["id"],
                    "verified_quantity": "10",
                    "verified_unit": "kg",
                    "verified_line_total_paise": 130000,
                    "is_verified": True,
                }
            ],
        },
    )
    assert app_res.status_code == 200
    posted = app_res.json()
    assert posted["payment_status"] == "UNPAID"
    assert posted["due_date"] == "2026-12-16"

    # Supplier outstanding reflects unpaid invoice
    sup_det = client.get(f"/api/v1/suppliers/{sup['id']}").json()
    assert sup_det["outstanding_paise"] == 130000

    # Overpayment rejected (422)
    bad_pay = client.post(
        f"/api/v1/invoices/{up['id']}/payment",
        headers={"X-CSRF-Token": csrf},
        json={"paid_paise": 200000},
    )
    assert bad_pay.status_code == 422

    # Partial payment
    part_pay = client.post(
        f"/api/v1/invoices/{up['id']}/payment",
        headers={"X-CSRF-Token": csrf},
        json={"paid_paise": 50000, "payment_note": "UPI advance"},
    )
    assert part_pay.status_code == 200
    assert part_pay.json()["payment_status"] == "PARTIAL"
    assert client.get(f"/api/v1/suppliers/{sup['id']}").json()["outstanding_paise"] == 80000

    # Full payment
    full_pay = client.post(
        f"/api/v1/invoices/{up['id']}/payment",
        headers={"X-CSRF-Token": csrf},
        json={"paid_paise": 130000},
    )
    assert full_pay.status_code == 200
    assert full_pay.json()["payment_status"] == "PAID"
    assert client.get(f"/api/v1/suppliers/{sup['id']}").json()["outstanding_paise"] == 0

    # GST Register CSV export includes GSTIN validation and CGST/SGST/Total columns
    gst_csv = client.get("/api/v1/purchases/export/gst.csv")
    assert gst_csv.status_code == 200
    assert "text/csv" in gst_csv.headers["content-type"]
    assert "Supplier GSTIN" in gst_csv.text
    assert "CGST (INR)" in gst_csv.text
    assert "KHT-01" in gst_csv.text
    assert "Khata Traders" in gst_csv.text

    # Tally XML export returns valid XML purchase vouchers
    import xml.etree.ElementTree as ET

    tally_xml = client.get("/api/v1/purchases/export/tally.xml")
    assert tally_xml.status_code == 200
    assert "application/xml" in tally_xml.headers["content-type"]
    root = ET.fromstring(tally_xml.text)
    vouchers = root.findall(".//VOUCHER")
    assert len(vouchers) == 1
    assert vouchers[0].findtext("VOUCHERNUMBER") == "KHT-01"
    assert vouchers[0].findtext("PARTYLEDGERNAME") == "Khata Traders"
