"""Security hardening unit tests: decompression bombs, CSV formula neutralization, eviction, redaction."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes.ledger import _safe_csv_cell
from app.core.config import Settings
from app.core.security import LoginLockoutTracker, SlidingWindowRateLimiter
from app.main import create_app
from app.services.invoice_intake import (
    MAX_IMAGE_DIMENSION,
    detect_valid_image_mime,
    resolve_stored_image_path,
)
from app.services.scan_worker import sanitize_scan_error


def test_csv_formula_injection_neutralization() -> None:
    assert _safe_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert _safe_csv_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert _safe_csv_cell("-2+3") == "'-2+3"
    assert _safe_csv_cell("@SUM(1,1)") == "'@SUM(1,1)"
    assert _safe_csv_cell("\t=1+1") == "'\t=1+1"
    assert _safe_csv_cell("\r+1") == "'\r+1"
    assert _safe_csv_cell("  =HYPERLINK(\"http://evil\")") == "'  =HYPERLINK(\"http://evil\")"
    assert _safe_csv_cell("Shree Traders") == "Shree Traders"


def test_oversized_pixel_dimension_image_rejected() -> None:
    buf = io.BytesIO()
    # Small compressed PNG size (<100KB) whose decoded pixel width exceeds MAX_IMAGE_DIMENSION
    Image.new("1", (MAX_IMAGE_DIMENSION + 50, 10), color=1).save(buf, format="PNG")
    raw = buf.getvalue()
    with pytest.raises(HTTPException) as exc:
        detect_valid_image_mime(raw)
    assert exc.value.status_code == 422
    assert "dimensions exceed safe" in exc.value.detail.lower()


def test_path_traversal_normalized_inside_vault(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    resolved = resolve_stored_image_path(vault, "../../etc/passwd")
    assert resolved.parent == vault.resolve()
    assert resolved.name == "passwd"


def test_scan_error_scrubs_paths_and_api_keys() -> None:
    msg = (
        "Failed reading D:\\AI Bill Scanner\\storage\\inv.png calling "
        "https://generativelanguage.googleapis.com?key=AIzaSyTestFakeKey1234567890abcdef"
    )
    cleaned = sanitize_scan_error(msg)
    assert "D:\\AI" not in cleaned
    assert "AIzaSyTestFakeKey" not in cleaned
    assert "[redacted-key]" in cleaned


def test_rate_limiter_and_lockout_prune_stale_keys() -> None:
    limiter = SlidingWindowRateLimiter(max_tracked_keys=5)
    for idx in range(10):
        allowed, _ = limiter.check(f"ip:{idx}", max_requests=2, window_seconds=60)
        assert allowed is True

    # Simulate window expiry cleanly by setting past monotonic timestamps and confirming pruning triggers
    stale_ts = time.monotonic() - 120.0
    for k in list(limiter._hits.keys()):
        limiter._hits[k] = [stale_ts]
    limiter.check("ip:new", max_requests=2, window_seconds=60)
    assert len(limiter._hits) == 1

    tracker = LoginLockoutTracker(max_failures=1, lockout_seconds=60, max_tracked_keys=3)
    for idx in range(4):
        tracker.record_failure(f"user:{idx}")
    assert len(tracker._locked_until) >= 1
    for k in list(tracker._locked_until.keys()):
        tracker._locked_until[k] = stale_ts
    tracker.record_failure("user:fresh")
    assert len(tracker._locked_until) == 1


def test_effective_session_https_only_defaults_and_override(tmp_path: Path) -> None:
    prod_default = Settings(
        app_env="production",
        session_https_only=None,
        v2_database_url=f"sqlite:///{(tmp_path / 'a.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
    )
    assert prod_default.effective_session_https_only is True

    prod_http_local = Settings(
        app_env="production",
        session_https_only=False,
        v2_database_url=f"sqlite:///{(tmp_path / 'b.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
    )
    assert prod_http_local.effective_session_https_only is False

    dev_default = Settings(
        app_env="development",
        session_https_only=None,
        v2_database_url=f"sqlite:///{(tmp_path / 'c.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
    )
    assert dev_default.effective_session_https_only is False


def test_app_lifespan_with_notification_sweep_enabled_clean_shutdown(tmp_path: Path) -> None:
    cfg = Settings(
        app_env="production",
        session_https_only=False,
        notification_sweep_enabled=True,
        notification_sweep_interval_seconds=60,
        v2_database_url=f"sqlite:///{(tmp_path / 'sweep.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(custom_settings=cfg)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


def test_cors_origins_parses_comma_separated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8080, http://127.0.0.1:8080")
    cfg = Settings(
        v2_database_url=f"sqlite:///{(tmp_path / 'cors.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
    )
    assert cfg.cors_origins == ["http://localhost:8080", "http://127.0.0.1:8080"]


def test_security_headers_csp_and_permissions_policy(tmp_path: Path) -> None:
    cfg = Settings(
        v2_database_url=f"sqlite:///{(tmp_path / 'headers.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(custom_settings=cfg)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert "default-src 'none'" in resp.headers.get("Content-Security-Policy", "")
        assert "camera=(self)" in resp.headers.get("Permissions-Policy", "")
        assert resp.headers.get("X-Frame-Options") == "DENY"


def test_sanitize_and_reencode_image_strips_exif_and_polyglot_tail() -> None:
    from app.services.invoice_intake import sanitize_and_reencode_image

    buf = io.BytesIO()
    img = Image.new("RGB", (32, 24), color=(10, 120, 40))
    exif = Image.Exif()
    exif[271] = "SecretPhoneCamera"
    img.save(buf, format="JPEG", exif=exif)
    dirty_bytes = buf.getvalue() + b"\n<script>alert('polyglot')</script>"

    cleaned = sanitize_and_reencode_image(dirty_bytes, "image/jpeg")
    assert b"SecretPhoneCamera" not in cleaned
    assert b"<script>" not in cleaned
    with Image.open(io.BytesIO(cleaned)) as out_img:
        assert out_img.size == (32, 24)
        assert not out_img.getexif()


def test_hsts_header_only_emitted_when_https_enabled(tmp_path: Path) -> None:
    cfg_http = Settings(
        app_env="production",
        session_https_only=False,
        v2_database_url=f"sqlite:///{(tmp_path / 'http.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage_http"),
    )
    with TestClient(create_app(custom_settings=cfg_http)) as c_http:
        r_http = c_http.get("/health")
        assert "Strict-Transport-Security" not in r_http.headers

    cfg_https = Settings(
        app_env="production",
        session_https_only=True,
        v2_database_url=f"sqlite:///{(tmp_path / 'https.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage_https"),
    )
    with TestClient(create_app(custom_settings=cfg_https)) as c_https:
        r_https = c_https.get("/health")
        assert "max-age=31536000" in r_https.headers.get("Strict-Transport-Security", "")


def test_production_rejects_unreplaced_placeholders(tmp_path: Path) -> None:
    import pytest

    cfg_secret = Settings(
        app_env="development",
        secret_key="REPLACE_WITH_64_CHAR_RANDOM_SECRET",
        v2_database_url=f"sqlite:///{(tmp_path / 'sec.db').as_posix()}",
        v2_storage_dir=str(tmp_path / "storage_sec"),
    )
    assert cfg_secret.secret_key != "REPLACE_WITH_64_CHAR_RANDOM_SECRET"
    assert len(cfg_secret.secret_key) >= 48

    with pytest.raises(ValueError, match="unreplaced placeholder"):
        Settings(
            app_env="production",
            v2_database_url="postgresql+psycopg://u:REPLACE_WITH_STRONG_DB_PASSWORD@postgres:5432/db",
            v2_storage_dir=str(tmp_path / "storage_bad"),
        )
