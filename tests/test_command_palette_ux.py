import pytest
from jinja2 import Environment, FileSystemLoader

def test_review_html_command_palette_render():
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

    # Command palette trigger button in navbar
    assert "openCommandPalette()" in rendered
    assert "Ctrl K" in rendered

    # Command palette spotlight modal
    assert 'id="commandPaletteModal"' in rendered
    assert 'id="cmdPaletteInput"' in rendered
    assert 'id="cmdPaletteResults"' in rendered
    assert "KiranaIQ Spotlight" in rendered

    # Command registry items
    assert "Overview & Analytics" in rendered
    assert "Bills & Invoices Workbench" in rendered
    assert "Price Intelligence" in rendered
    assert "Supplier Directory" in rendered
    assert "Export Tally Prime XML" in rendered
    assert "Export Excel CSV" in rendered
    assert "Run Gemini Scan Worker" in rendered
    assert "toggleCommandPalette" in rendered
