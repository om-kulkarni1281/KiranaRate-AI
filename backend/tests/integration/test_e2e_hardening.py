"""Comprehensive E2E workflow, negative security, pagination, readiness, and WAL backup tests."""

from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.main import create_app
from app.providers.notifications import MockNotificationProvider
from scripts.backup_db import backup_sqlite_database, restore_sqlite_database


def _jpeg_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), color=color).save(buf, format="JPEG")
    return buf.getvalue()


def test_full_end_to_end_procurement_security_pagination_and_backup(
    migrated_db_url: str, tmp_path: Path
) -> None:
    provider = MockNotificationProvider(bot_username="KiranaIQE2EBot")
    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    settings = Settings(
        app_env="test",
        secret_key="e2e-test-secret-key-at-least-32-chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage" / "invoices"),
        rate_limit_enabled=False,
        notification_provider="mock",
        telegram_webhook_secret="e2e-whsec-123",
    )
    app = create_app(settings, custom_notification_provider=provider)

    with TestClient(app) as client:
        # 1. Health, Readiness & Security Headers
        h = client.get("/health")
        r = client.get("/ready")
        assert h.status_code == 200
        assert r.status_code == 200
        assert h.headers["X-Content-Type-Options"] == "nosniff"
        assert h.headers["X-Frame-Options"] == "DENY"
        assert "strict-origin" in h.headers["Referrer-Policy"]

        # 2. First-time Setup + CSRF Enforcement + Lockout Test
        status_res = client.get("/api/v1/auth/status").json()
        csrf = status_res["csrf_token"]
        assert client.post("/api/v1/auth/setup", json={}).status_code == 403  # missing CSRF

        setup_res = client.post(
            "/api/v1/auth/setup",
            headers={"X-CSRF-Token": csrf},
            json={
                "username": "kiranashop",
                "email": "shop@kiranaiq.in",
                "password": "StrongPassword1",
                "confirm_password": "StrongPassword1",
            },
        )
        assert setup_res.status_code == 201

        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        # Trigger brute-force lockout (5 bad attempts -> 6th returns 429)
        for _ in range(5):
            bad = client.post(
                "/api/v1/auth/login",
                headers={"X-CSRF-Token": csrf},
                json={"identifier": "kiranashop", "password": "WrongPassword9"},
            )
            assert bad.status_code == 401
        locked = client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"identifier": "kiranashop", "password": "StrongPassword1"},
        )
        assert locked.status_code == 429

        # Reset lockout for legitimate E2E continuation
        from app.core.security import login_lockout

        login_lockout.reset()
        login_res = client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"identifier": "kiranashop", "password": "StrongPassword1"},
        )
        assert login_res.status_code == 200
        csrf = login_res.json()["csrf_token"]

        # 3. Link Telegram Account cleanly
        link_tok = client.post(
            "/api/v1/notifications/telegram/link-token",
            headers={"X-CSRF-Token": csrf},
        ).json()["verification_token"]
        wh = client.post(
            "/api/v1/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "e2e-whsec-123"},
            json={
                "update_id": 5001,
                "message": {"chat": {"id": 91919191, "username": "kirana_boss"}, "text": f"/start {link_tok}"},
            },
        )
        assert wh.status_code == 200 and wh.json()["linked"] is True

        # 4. Create Canonical Product + Formula-Injection Supplier Name for CSV Test
        prod_id = client.post(
            "/api/v1/products",
            headers={"X-CSRF-Token": csrf},
            json={
                "sku_code": "OIL-SUN-1L",
                "name": "Fortune Sunflower Oil",
                "category": "Cooking Oil",
                "pack_size_label": "1 L",
                "pack_value": "1",
                "pack_unit": "l",
            },
        ).json()["id"]
        sup_low = client.post(
            "/api/v1/suppliers",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Metro Cash Wholesale"},
        ).json()["id"]
        sup_high = client.post(
            "/api/v1/suppliers",
            headers={"X-CSRF-Token": csrf},
            json={"name": "=SUM(1,1) Agro Agency"},
        ).json()["id"]

        today = date.today()
        # 5. Upload & Verify Bill #1 (Metro: ₹130/L)
        up1 = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("bill1.jpg", _jpeg_bytes((20, 60, 100)), "image/jpeg")},
        )
        assert up1.status_code == 201
        inv1_id = up1.json()["id"]
        inv1_detail = client.get(f"/api/v1/invoices/{inv1_id}").json()

        # Negative test: Incompatible unit ('kg' for a '1000_ml' product) must fail cleanly (422) and NOT post
        bad_unit = client.post(
            f"/api/v1/invoices/{inv1_id}/approve",
            headers={"X-CSRF-Token": csrf},
            json={
                "supplier_id": sup_low,
                "invoice_number": "E2E-1",
                "invoice_date": (today - timedelta(days=2)).isoformat(),
                "total_paise": 130000,
                "lines": [
                    {
                        "id": inv1_detail["lines"][0]["id"],
                        "line_number": 1,
                        "product_id": prod_id,
                        "verified_quantity": "10",
                        "verified_unit": "kg",
                        "verified_line_total_paise": 130000,
                        "is_verified": True,
                    }
                ],
            },
        )
        assert bad_unit.status_code == 422

        # Approve Bill #1 properly (10 x 1L @ ₹130/L)
        ok1 = client.post(
            f"/api/v1/invoices/{inv1_id}/approve",
            headers={"X-CSRF-Token": csrf},
            json={
                "supplier_id": sup_low,
                "invoice_number": "E2E-1",
                "invoice_date": (today - timedelta(days=2)).isoformat(),
                "total_paise": 130000,
                "lines": [
                    {
                        "id": inv1_detail["lines"][0]["id"],
                        "line_number": 1,
                        "product_id": prod_id,
                        "verified_quantity": "10",
                        "verified_unit": "l",
                        "verified_line_total_paise": 130000,
                        "is_verified": True,
                    }
                ],
            },
        )
        assert ok1.status_code == 200 and ok1.json()["status"] == "POSTED"

        # 6. Upload & Approve Bill #2 (Agro Agency: 5000 ml (5L) @ ₹150/L => ₹750.00!)
        up2 = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("bill2.jpg", _jpeg_bytes((110, 40, 20)), "image/jpeg")},
        )
        assert up2.status_code == 201
        inv2_id = up2.json()["id"]
        inv2_detail = client.get(f"/api/v1/invoices/{inv2_id}").json()

        ok2 = client.post(
            f"/api/v1/invoices/{inv2_id}/approve",
            headers={"X-CSRF-Token": csrf},
            json={
                "supplier_id": sup_high,
                "invoice_number": "E2E-2",
                "invoice_date": today.isoformat(),
                "total_paise": 75000,
                "lines": [
                    {
                        "id": inv2_detail["lines"][0]["id"],
                        "line_number": 1,
                        "product_id": prod_id,
                        "verified_quantity": "5000",
                        "verified_unit": "ml",
                        "verified_line_total_paise": 75000,
                        "is_verified": True,
                    }
                ],
            },
        )
        assert ok2.status_code == 200

        # 7. Verify Pagination, SQL Injection Resistance, CSV Neutralization, Alert & Telegram Delivery
        sqli = client.get("/api/v1/purchases?search=' OR 1=1 --")
        assert sqli.status_code == 200 and sqli.json()["total"] == 0

        page2 = client.get("/api/v1/purchases?limit=1&offset=1")
        assert page2.status_code == 200
        assert page2.json()["total"] == 2
        assert page2.json()["total_net_amount_paise"] == 205000
        assert len(page2.json()["items"]) == 1

        inv_page = client.get("/api/v1/invoices?limit=1&offset=1")
        assert inv_page.status_code == 200 and inv_page.json()["total"] == 2 and len(inv_page.json()["items"]) == 1

        csv_res = client.get("/api/v1/purchases/export/csv")
        assert csv_res.status_code == 200
        assert "'=SUM(1,1) Agro Agency" in csv_res.text

        alerts = client.get("/api/v1/alerts").json()
        assert alerts["total"] == 1
        assert alerts["items"][0]["price_diff_paise"] == 2000  # ₹150 - ₹130 = ₹20/L
        assert any("Fortune Sunflower Oil" in m.text for m in provider.sent_messages)

        overview = client.get("/api/v1/dashboard/overview").json()
        assert overview["total_verified_purchases_paise"] == 205000

    # 8. WAL-Safe Online Backup & Restore Verification
    backup_dir = tmp_path / "backups"
    bkp_path = backup_sqlite_database(db_file, backup_dir)
    assert bkp_path.is_file()
    restored_db = tmp_path / "restored.db"
    restore_sqlite_database(bkp_path, restored_db)
    assert restored_db.is_file()
