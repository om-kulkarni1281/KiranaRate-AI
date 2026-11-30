import pytest
from starlette.testclient import TestClient
from jinja2 import Environment, FileSystemLoader
from app.main import app
from app.services.negotiation_generator import NegotiationGenerator


def test_negotiation_generator_custom_note():
    note = NegotiationGenerator.generate_custom_note(
        sku="ATTA-AASHIRVAAD-10KG",
        product_name="Aashirvaad Atta 10kg",
        high_supplier="Metro Cash & Carry",
        low_supplier="Reliance Wholesale",
        high_rate_inr=420.0,
        low_rate_inr=395.0,
        high_date_str="30-Nov-2026",
    )
    assert note.sku == "ATTA-AASHIRVAAD-10KG"
    assert note.gap_diff_inr == 25.0
    assert note.gap_pct == 6.33
    assert "Namaste Metro Cash & Carry" in note.english_message
    assert "Rs 420.00/unit" in note.english_message
    assert "Rs 395.00/unit" in note.english_message
    assert "Hamare 30-Nov-2026 ke bill me" in note.hinglish_message
    assert "api.whatsapp.com/send?text=" in note.whatsapp_url_en
    assert "api.whatsapp.com/send?text=" in note.whatsapp_url_hi


def test_api_negotiation_draft_endpoint():
    with TestClient(app) as client:
        res = client.post(
            "/api/negotiation/draft",
            json={
                "sku": "SUGAR-M-1KG",
                "product_name": "Madhur Sugar 1kg",
                "high_supplier": "Distributor A",
                "low_supplier": "Distributor B",
                "high_rate_inr": 42.0,
                "low_rate_inr": 38.5,
                "bill_date": "28-Nov-2026",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["sku"] == "SUGAR-M-1KG"
        assert data["gap_diff_inr"] == 3.5
        assert "Distributor A" in data["english_message"]
        assert "Rs 38.50/unit" in data["hinglish_message"]
        assert "api.whatsapp.com/send" in data["whatsapp_url_hi"]


def test_bill_detail_negotiation_modal_and_benchmarks_render():
    env = Environment(loader=FileSystemLoader("ui/templates"))
    tmpl = env.get_template("bill_detail.html")

    mock_bill = {
        "bill_id": "b_123",
        "supplier_name": "Metro Cash & Carry",
        "bill_date": "2026-11-30",
        "status": "pending_review",
    }
    mock_lines = [
        {
            "review_id": "rev_1",
            "line_no": 1,
            "product_raw": "Aashirvaad Atta 10kg",
            "rate_raw": "420",
            "line_total_raw": "840",
            "sku": "ATTA-AASHIRVAAD-10KG",
            "units": 2,
            "net_amount": "840.00",
            "reviewed": "NO",
        }
    ]
    mock_benchmarks = {
        "rev_1": {
            "sku": "ATTA-AASHIRVAAD-10KG",
            "product_name": "Aashirvaad Atta 10kg",
            "high_supplier": "Metro Cash & Carry",
            "low_supplier": "Reliance Wholesale",
            "high_rate_inr": 420.0,
            "low_rate_inr": 395.0,
            "diff_inr": 25.0,
            "gap_pct": 6.3,
            "english_message": "Namaste Metro Cash & Carry, rate was 420 vs 395",
            "hinglish_message": "Namaste Metro Cash & Carry ji, rate 420 laga hai vs 395",
            "whatsapp_url_en": "https://api.whatsapp.com/send?text=en",
            "whatsapp_url_hi": "https://api.whatsapp.com/send?text=hi",
        }
    }

    rendered = tmpl.render(
        bill=mock_bill,
        lines=mock_lines,
        products=[{"sku": "ATTA-AASHIRVAAD-10KG", "product_name": "Aashirvaad Atta 10kg"}],
        benchmarks=mock_benchmarks,
        image_url=None,
        csrf_token="token_xyz",
    )

    # Rate Alert Pill & Button
    assert "Rate Alert:" in rendered
    assert "+₹25.0/u" in rendered
    assert "Reliance Wholesale" in rendered
    assert "btn-open-negotiation" in rendered
    assert "Draft WhatsApp" in rendered

    # Modal Elements
    assert 'id="negotiationModal"' in rendered
    assert "Supplier Rate Negotiation Note" in rendered
    assert "tabHinglish" in rendered
    assert "tabEnglish" in rendered
    assert "negMessageText" in rendered
    assert "copyNegotiationMessage" in rendered
    assert "btnSendWhatsApp" in rendered
