import pytest
from starlette.testclient import TestClient
from jinja2 import Environment, FileSystemLoader
from app.main import app
from app.services.sample_generator import SAMPLE_METADATA, get_sample_image_bytes


def test_sample_metadata_and_image_generator():
    assert len(SAMPLE_METADATA) == 3
    sample_ids = [s["id"] for s in SAMPLE_METADATA]
    assert "fmcg_metro" in sample_ids
    assert "mandi_grain" in sample_ids
    assert "distributor_slip" in sample_ids

    for s_id in sample_ids:
        img_bytes = get_sample_image_bytes(s_id)
        assert img_bytes is not None
        assert len(img_bytes) > 1000
        # Valid JPEG SOI marker
        assert img_bytes[:2] == b"\xff\xd8"


def test_api_samples_list_and_image_endpoints():
    with TestClient(app) as client:
        # 1. List samples
        res = client.get("/api/samples")
        assert res.status_code == 200
        data = res.json()
        assert "samples" in data
        assert len(data["samples"]) == 3

        # 2. Get sample image bytes
        res_img = client.get("/api/samples/fmcg_metro/image")
        assert res_img.status_code == 200
        assert res_img.headers["content-type"] == "image/jpeg"
        assert len(res_img.content) > 1000


def test_api_sample_load_direct(make_bill):
    with TestClient(app) as client:
        # Load sample without auth should require login or 401
        res = client.post("/api/samples/fmcg_metro/load")
        assert res.status_code in [401, 303]


def test_review_html_renders_sample_playground_and_scan_overlay():
    env = Environment(loader=FileSystemLoader("ui/templates"))
    tmpl = env.get_template("review.html")

    class MockReq:
        query_params = {}

    rendered = tmpl.render(
        request=MockReq(),
        bills=[],
        active_tab="ALL",
        stats={"total": 0, "queued": 0, "pending_review": 0, "approved": 0, "posted": 0, "rejected": 0},
        csrf_token="test_token",
    )

    # Playground strip & buttons
    assert "Demo Playground" in rendered
    assert "testSampleInvoiceDirect('fmcg_metro')" in rendered
    assert "testSampleInvoiceDirect('mandi_grain')" in rendered
    assert "testSampleInvoiceDirect('distributor_slip')" in rendered

    # Live Scan Progress Overlay & animated checklist
    assert 'id="liveScanOverlay"' in rendered
    assert 'id="liveScanProgressBar"' in rendered
    assert "Gemini Vision Multimodal tabular OCR" in rendered
    assert "Fuzzy SKU normalization & catalog matching" in rendered
    assert "Arithmetic reconciliation & tax validation" in rendered
    assert "animateScanProgress" in rendered
