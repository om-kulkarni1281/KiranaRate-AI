import pytest
from starlette.testclient import TestClient
from jinja2 import Environment, FileSystemLoader
from app.main import app
from app.models import Bill, BillStatus, CostBasis, Product, ProductActive, Purchase, Supplier
from app.storage.base import BaseStore
from datetime import date, datetime, timezone


def test_ui_export_unauthenticated_redirects():
    with TestClient(app) as client:
        res_csv = client.get("/ui/export/csv", follow_redirects=False)
        assert res_csv.status_code == 303
        assert "/ui/login" in res_csv.headers["location"]

        res_tally = client.get("/ui/export/tally", follow_redirects=False)
        assert res_tally.status_code == 303
        assert "/ui/login" in res_tally.headers["location"]


def test_ui_export_authenticated_success(client: TestClient, store: BaseStore, make_bill):
    # Setup test supplier, product, and purchase
    sup = Supplier(supplier_id="sup_export_test", supplier_name="Metro Cash & Carry")
    store.upsert_supplier(sup)

    prod = Product(sku="ATTA-10KG", product_name="Aashirvaad Atta 10kg", active=ProductActive.YES)
    store.upsert_product(prod)

    bill = make_bill(
        bill_id="bill_export_test",
        supplier_id="sup_export_test",
        supplier_raw="Metro Cash & Carry",
        invoice_no="INV-9901",
        invoice_date=date(2026, 11, 30),
        status=BillStatus.POSTED,
    )

    purchase = Purchase(
        purchase_id="pur_export_test",
        bill_id="bill_export_test",
        sku="ATTA-10KG",
        supplier_id="sup_export_test",
        invoice_no="INV-9901",
        invoice_date=date(2026, 11, 30),
        cost_basis=CostBasis.EX_GST,
        units=5,
        net_paise=205000,
        posted_at=datetime.now(timezone.utc),
    )
    store.insert_purchase(purchase)

    # 1. Test CSV Export
    res_csv = client.get("/ui/export/csv")
    assert res_csv.status_code == 200
    assert res_csv.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=KiranaIQ_Purchases_" in res_csv.headers["content-disposition"]
    csv_text = res_csv.text
    assert "Invoice Date,Invoice No,Supplier ID" in csv_text
    assert "ATTA-10KG" in csv_text
    assert "Metro Cash & Carry" in csv_text

    # 2. Test Tally Prime XML Export
    res_tally = client.get("/ui/export/tally")
    assert res_tally.status_code == 200
    assert "application/xml" in res_tally.headers["content-type"]
    assert "attachment; filename=KiranaIQ_Tally_Vouchers_" in res_tally.headers["content-disposition"]
    xml_text = res_tally.text
    assert "<ENVELOPE>" in xml_text
    assert "<VOUCHER" in xml_text
    assert "Metro Cash &amp; Carry" in xml_text
    assert "Aashirvaad Atta 10kg" in xml_text


def test_review_html_export_hub_modal_render():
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
        csrf_token="test_token",
    )

    assert "Export Center (Tally / CSV)" in rendered
    assert 'id="exportModal"' in rendered
    assert "Accounting & Tax Export Hub" in rendered
    assert "Tally Prime XML Vouchers" in rendered
    assert "Excel / Google Sheets Ledger" in rendered
    assert 'href="/ui/export/tally"' in rendered
    assert 'href="/ui/export/csv"' in rendered
