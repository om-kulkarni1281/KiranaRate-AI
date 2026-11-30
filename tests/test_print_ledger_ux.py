"""
Tests for Feature D: Print-Ready Daily Purchase Ledger & EOD Reconciliation Sheet.
"""
import pytest
from jinja2 import Environment, FileSystemLoader
from starlette.testclient import TestClient
from app.main import app
from app.storage.base import BaseStore


def test_print_ledger_elements_rendered():
    env = Environment(loader=FileSystemLoader("ui/templates"))
    tmpl = env.get_template("review.html")

    class MockReq:
        query_params = {}

    rendered = tmpl.render(
        request=MockReq(),
        current_view="bills",
        bills=[],
        status_filter="ALL",
        status_counts={"ALL": 0, "QUEUED": 0, "REVIEW": 0, "APPROVED": 0, "POSTED": 0, "REJECTED": 0},
        metrics={"total": 0, "queued": 0, "pending_review": 0, "approved": 0, "posted": 0, "rejected": 0, "total_spend_paise": 0, "saved_paise": 0},
        csrf_token="test_csrf_token",
    )

    # Print button in toolbar
    assert "Print EOD Ledger" in rendered
    assert "window.print()" in rendered

    # Print-only header for A4 reconciliation sheet
    assert "print-only-header" in rendered
    assert "KiranaIQ — Daily Purchase Inward Ledger" in rendered
    assert "STORE RECONCILIATION SHEET" in rendered
    assert "Sign-Off:" in rendered

    # Print media query styles
    assert "@media print" in rendered
    assert "A4 portrait" in rendered
    assert ".no-print" in rendered

    # Spotlight command palette integration
    assert "Print Purchase Ledger (EOD Reconciliation)" in rendered


def test_print_ledger_view_authenticated(client: TestClient, store: BaseStore):
    res = client.get("/ui/bills")
    assert res.status_code == 200
    assert "Print EOD Ledger" in res.text
    assert "KiranaIQ — Daily Purchase Inward Ledger" in res.text
