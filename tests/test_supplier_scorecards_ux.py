"""
Tests for Feature C: Supplier Price Competitiveness & Procurement Scorecards.
"""
import pytest
from jinja2 import Environment, FileSystemLoader
from starlette.testclient import TestClient
from app.main import app
from app.models import Supplier, ProductActive
from app.storage.base import BaseStore


def test_supplier_scorecards_template_rendering():
    env = Environment(loader=FileSystemLoader("ui/templates"))
    tmpl = env.get_template("review.html")

    class MockReq:
        query_params = {}

    dummy_scorecards = [
        {
            "supplier_id": "SUP_TEST_01",
            "supplier_name": "Metro Cash & Carry",
            "active": "YES",
            "bills_count": 5,
            "spend_inr": 12450.50,
            "leak_count": 0,
            "rating_label": "🏆 Best Rate Leader",
            "rating_badge": "badge-APPROVED",
        },
        {
            "supplier_id": "SUP_TEST_02",
            "supplier_name": "Agrawal Traders",
            "active": "YES",
            "bills_count": 2,
            "spend_inr": 4500.00,
            "leak_count": 2,
            "rating_label": "⚠️ 2 Price Leak(s)",
            "rating_badge": "badge-REJECTED",
        }
    ]

    rendered = tmpl.render(
        request=MockReq(),
        current_view="suppliers",
        suppliers=[
            Supplier(supplier_id="SUP_TEST_01", supplier_name="Metro Cash & Carry", active=ProductActive.YES),
            Supplier(supplier_id="SUP_TEST_02", supplier_name="Agrawal Traders", active=ProductActive.YES),
        ],
        supplier_scorecards=dummy_scorecards,
        status_filter="ALL",
        status_counts={"ALL": 0, "QUEUED": 0, "REVIEW": 0, "APPROVED": 0, "POSTED": 0, "REJECTED": 0},
        metrics={"total": 0, "queued": 0, "pending_review": 0, "approved": 0, "posted": 0, "rejected": 0, "total_spend_paise": 0, "saved_paise": 0},
        csrf_token="test_token",
    )

    # Scorecard Header and KPIs
    assert "Supplier Price Competitiveness &amp; Reliability Scorecards" in rendered or "Supplier Price Competitiveness & Reliability Scorecards" in rendered
    assert "Total Vendors" in rendered
    assert "Active Suppliers" in rendered
    assert "Total Procurement Spend" in rendered
    assert "Price Gaps Flagged" in rendered

    # Scorecard Table contents
    assert "Metro Cash &amp; Carry" in rendered or "Metro Cash & Carry" in rendered
    assert "SUP_TEST_01" in rendered
    assert "🏆 Best Rate Leader" in rendered
    assert "₹12450.50" in rendered
    assert "5 bill(s)" in rendered

    assert "Agrawal Traders" in rendered
    assert "⚠️ 2 Leak(s)" in rendered
    assert "badge-REJECTED" in rendered


def test_supplier_scorecards_live_endpoint(client: TestClient, store: BaseStore):
    sup = Supplier(supplier_id="sup_score_test", supplier_name="Delhi Wholesale Mandi", active=ProductActive.YES)
    store.upsert_supplier(sup)

    res = client.get("/ui/bills?view=suppliers")
    assert res.status_code == 200
    assert "Supplier Price Competitiveness" in res.text
    assert "Delhi Wholesale Mandi" in res.text
