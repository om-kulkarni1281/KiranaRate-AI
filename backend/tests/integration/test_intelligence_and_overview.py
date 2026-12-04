"""Integration tests for Cross-Supplier Price Intelligence & Dashboard Overview APIs."""

from __future__ import annotations

import io
from datetime import date, timedelta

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


def _post_verified_bill(
    client: TestClient,
    csrf: str,
    *,
    color: tuple[int, int, int],
    supplier_id: int,
    invoice_no: str,
    inv_date: date,
    product_id: int,
    qty: str,
    unit: str,
    line_total_paise: int,
) -> None:
    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": (f"{invoice_no}.png", _png_bytes(color), "image/png")},
    )
    assert up.status_code == 201
    inv_id = up.json()["id"]
    detail = client.get(f"/api/v1/invoices/{inv_id}").json()

    app_res = client.post(
        f"/api/v1/invoices/{inv_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": supplier_id,
            "invoice_number": invoice_no,
            "invoice_date": inv_date.isoformat(),
            "total_paise": line_total_paise,
            "lines": [
                {
                    "id": detail["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": product_id,
                    "verified_quantity": qty,
                    "verified_unit": unit,
                    "verified_line_total_paise": line_total_paise,
                    "is_verified": True,
                }
            ],
        },
    )
    assert app_res.status_code == 200


def test_cross_supplier_price_comparison_exclusion_and_dashboard_consistency(
    client: TestClient,
) -> None:
    csrf = _bootstrap_login(client)
    today = date.today()

    # Product: 500g Sugar Pack (canonical unit: 500_g)
    sugar = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": csrf},
        json={
            "sku_code": "SGR-500G",
            "name": "Madhur Sugar",
            "category": "Staples",
            "pack_size_label": "500g",
            "pack_value": "500",
            "pack_unit": "g",
        },
    ).json()

    sup_a = client.post(
        "/api/v1/suppliers", headers={"X-CSRF-Token": csrf}, json={"name": "Supplier A"}
    ).json()
    sup_b = client.post(
        "/api/v1/suppliers", headers={"X-CSRF-Token": csrf}, json={"name": "Supplier B"}
    ).json()
    sup_c = client.post(
        "/api/v1/suppliers", headers={"X-CSRF-Token": csrf}, json={"name": "Supplier C"}
    ).json()

    # Supplier A: 10 packs of 500g at ₹500 -> ₹50.00 / 500g (5000 paise)
    _post_verified_bill(
        client,
        csrf,
        color=(10, 20, 30),
        supplier_id=sup_a["id"],
        invoice_no="A-101",
        inv_date=today - timedelta(days=5),
        product_id=sugar["id"],
        qty="10",
        unit="pack",
        line_total_paise=50000,
    )

    # Supplier B: billed in kg! 5 kg (= 10 packs of 500g) for ₹460 -> ₹46.00 / 500g (4600 paise)
    _post_verified_bill(
        client,
        csrf,
        color=(40, 50, 60),
        supplier_id=sup_b["id"],
        invoice_no="B-201",
        inv_date=today - timedelta(days=2),
        product_id=sugar["id"],
        qty="5",
        unit="kg",
        line_total_paise=46000,
    )

    # Supplier C: billed in ambiguous "carton" -> ₹800 -> MUST be excluded from auto-comparison!
    _post_verified_bill(
        client,
        csrf,
        color=(70, 80, 90),
        supplier_id=sup_c["id"],
        invoice_no="C-301",
        inv_date=today - timedelta(days=1),
        product_id=sugar["id"],
        qty="2",
        unit="carton",
        line_total_paise=80000,
    )

    intel_list = client.get("/api/v1/intelligence/products?lookback_days=30&min_gap_pct=2").json()
    assert len(intel_list["items"]) == 1
    assert intel_list["total_excluded_records"] == 1
    assert "historical" in intel_list["disclaimer"].lower()

    summary = intel_list["items"][0]
    assert summary["supplier_count"] == 2  # Supplier C excluded!
    assert summary["excluded_count"] == 1
    assert summary["best_historical_rate_paise"] == 4600
    assert summary["best_supplier_name"] == "Supplier B"
    assert summary["highest_historical_rate_paise"] == 5000
    assert summary["highest_supplier_name"] == "Supplier A"
    assert summary["latest_rate_paise"] == 4600
    # Average: (50000 + 46000) / (10 + 10) = 4800 paise
    assert summary["average_historical_rate_paise"] == 4800
    assert summary["price_diff_paise"] == 400
    # 400 / 4600 * 100 = 8.70%
    assert summary["pct_diff"] == "8.70"
    assert summary["is_meaningful_gap"] is True
    # Standard base rate per 1kg = 4600 * 2 = 9200 paise (₹92.00/kg)
    assert summary["best_standard_base_rate_paise"] == 9200
    assert summary["standard_base_unit_label"] == "1 kg"

    # Detail view includes trend and explicit exclusion reason
    detail = client.get(f"/api/v1/intelligence/products/{sugar['id']}?lookback_days=30").json()
    assert len(detail["suppliers"]) == 2
    assert len(detail["trend"]) == 2
    assert len(detail["excluded_purchases"]) == 1
    assert "carton" in detail["excluded_purchases"][0]["reason"].lower()

    # Dashboard overview reconciles 100% with DB purchases (50000 + 46000 + 80000 = 176000)
    overview = client.get("/api/v1/dashboard/overview?lookback_days=30").json()
    assert overview["total_verified_purchases_paise"] == 176000
    assert overview["total_verified_purchases_count"] == 3
    assert overview["posted_invoices_count"] == 3
    assert overview["active_suppliers_count"] == 3
    assert overview["tracked_products_count"] == 1
    assert len(overview["meaningful_price_differences"]) == 1
    assert overview["meaningful_price_differences"][0]["pct_diff"] == "8.70"

    # High threshold excludes the 8.70% gap cleanly
    high_thresh = client.get("/api/v1/intelligence/products?lookback_days=30&min_gap_pct=15").json()
    assert high_thresh["items"][0]["is_meaningful_gap"] is False

    # Reorder Assistant CSV export includes cheapest verified supplier ("Supplier B" @ ₹46.00)
    reorder_csv = client.get("/api/v1/intelligence/reorder-sheet.csv?lookback_days=30&min_gap_pct=2")
    assert reorder_csv.status_code == 200
    assert "text/csv" in reorder_csv.headers["content-type"]
    assert "Supplier B" in reorder_csv.text
    assert "46.00" in reorder_csv.text

    # Business Forecasting endpoint computes run-rate & restock cadence from verified purchases
    forecast = client.get("/api/v1/intelligence/forecast?lookback_days=30&horizon_days=30").json()
    assert forecast["historical_spend_paise"] == 176000
    assert forecast["projected_spend_paise"] > 0
    assert forecast["top_categories"][0]["category"] == "Staples"
    assert forecast["restock_candidates"][0]["sku_code"] == "SGR-500G"
    assert forecast["restock_candidates"][0]["order_count"] == 3

    # Supplier Purchase Orders endpoint groups cheapest items by supplier
    po_res = client.get("/api/v1/intelligence/purchase-orders?lookback_days=30&min_gap_pct=2")
    assert po_res.status_code == 200
    po_body = po_res.json()
    assert po_body["total_orders"] == 1
    assert po_body["orders"][0]["supplier_name"] == "Supplier B"
    assert po_body["orders"][0]["items"][0]["sku_code"] == "SGR-500G"
    assert "Purchase Order — Supplier B" in po_body["orders"][0]["whatsapp_text"]
