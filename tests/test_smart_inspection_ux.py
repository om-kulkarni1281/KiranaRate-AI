import pytest
from jinja2 import Environment, FileSystemLoader

def test_bill_detail_smart_canvas_and_batch_ai():
    env = Environment(loader=FileSystemLoader("ui/templates"))
    tmpl = env.get_template("bill_detail.html")
    
    mock_bill = {
        "bill_id": "test_bill_001",
        "supplier_name": "Metro Cash & Carry",
        "bill_date": "2026-11-30",
        "total_amount_paise": 150000,
        "tax_amount_paise": 7500,
        "round_off_paise": 0,
        "status": "pending_review",
        "image_path": "bills/test.jpg"
    }
    
    mock_lines = [
        {
            "review_id": "rev_1",
            "raw_item_name": "Aashirvaad Atta 10kg",
            "qty": 2,
            "unit": "BAG",
            "rate_paise": 42000,
            "amount_paise": 84000,
            "gst_pct": 5,
            "sku": ""
        }
    ]
    
    mock_suggestions = {
        "rev_1": {"sku": "ATTA-AASHIRVAAD-10KG", "confidence": 94}
    }
    
    rendered = tmpl.render(
        bill=mock_bill,
        lines=mock_lines,
        products=[{"sku": "ATTA-AASHIRVAAD-10KG", "product_name": "Aashirvaad Atta 10kg"}],
        suggestions=mock_suggestions,
        image_url="/api/bills/test_bill_001/image",
        csrf_token="test_token"
    )
    
    # Assert Inspection Canvas tools exist
    assert "btnContrastToggle" in rendered
    assert "zoomLevelIndicator" in rendered
    assert "Inspection Canvas" in rendered
    assert "rotateImg(90)" in rendered
    assert "toggleContrast()" in rendered
    assert "resetImg()" in rendered

    # Assert 1-Click Accept All AI suggestions exists
    assert "btnAcceptAllAI" in rendered
    assert "acceptAllAISuggestions()" in rendered
    assert 'data-ai-suggested-sku="ATTA-AASHIRVAAD-10KG"' in rendered
    assert 'data-target-select="sku_select_rev_1"' in rendered

    # Assert Keyboard shortcuts and toast notification logic exist
    assert "acceptAllAISuggestions" in rendered
    assert "showToast" in rendered
    assert "applyImgTransform" in rendered
