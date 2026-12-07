"""Integration tests for P4: WhatsApp Cloud API, Khata aging/reminders, Weekly Digest, and Smart Reorder."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.core.security import hash_password
from app.main import create_app
from app.models import Invoice, InvoiceStatus, Product, Purchase, Store, Supplier, User


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color=(245, 245, 245)).save(buf, format="PNG")
    return buf.getvalue()


def test_p4_whatsapp_khata_aging_digest_and_smart_reorder(
    migrated_db_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage = tmp_path / "storage"
    storage.mkdir(parents=True, exist_ok=True)
    today = date.today()

    with SessionLocal() as db:
        store_a = Store(name="P4 Alpha Store", owner_name="Alpha", is_active=True)
        store_b = Store(name="P4 Beta Store", owner_name="Beta", is_active=True)
        db.add_all([store_a, store_b])
        db.flush()

        owner_a = User(
            username="p4_alpha",
            email="p4a@example.com",
            owner_name="Alpha",
            password_hash=hash_password("AlphaPass!123"),
            role="STORE_OWNER",
            is_active=True,
            store_id=store_a.id,
            telegram_chat_id="999000111",
        )
        owner_b = User(
            username="p4_beta",
            email="p4b@example.com",
            owner_name="Beta",
            password_hash=hash_password("BetaPass!123"),
            role="STORE_OWNER",
            is_active=True,
            store_id=store_b.id,
        )
        sup_a = Supplier(store_id=store_a.id, name="Ganesh Traders", normalized_name="ganesh traders")
        prod_a = Product(
            store_id=store_a.id,
            sku_code="OIL-1L",
            name="Fortune Oil 1L",
            normalized_name="fortune oil",
            pack_size_label="1L",
            pack_value=Decimal("1.000"),
            pack_unit="l",
            canonical_unit_key="1 l",
        )
        db.add_all([owner_a, owner_b, sup_a, prod_a])
        db.flush()

        # Overdue posted invoice for Store A (20 days old, due 5 days ago)
        inv_overdue = Invoice(
            store_id=store_a.id,
            invoice_uid="p4-inv-overdue",
            source="WEB",
            image_path="o.png",
            image_sha256="c" * 64,
            mime_type="image/png",
            file_size_bytes=120,
            status=InvoiceStatus.POSTED,
            supplier_id=sup_a.id,
            invoice_number="GT-55",
            invoice_date=today - timedelta(days=20),
            total_paise=50000,
            payment_status="UNPAID",
            paid_paise=0,
            due_date=today - timedelta(days=5),
        )
        db.add(inv_overdue)
        db.flush()

        from app.models import InvoiceLine

        ln1 = InvoiceLine(
            invoice_id=inv_overdue.id,
            line_number=1,
            raw_product_name="Fortune Oil 1L",
            product_id=prod_a.id,
            verified_quantity=Decimal("10.000"),
            verified_unit="l",
            verified_line_total_paise=50000,
            is_verified=True,
        )
        db.add(ln1)
        db.flush()

        db.add(
            Purchase(
                store_id=store_a.id,
                invoice_id=inv_overdue.id,
                invoice_line_id=ln1.id,
                product_id=prod_a.id,
                supplier_id=sup_a.id,
                purchase_date=today - timedelta(days=20),
                quantity=Decimal("10.000"),
                unit="l",
                normalized_quantity=Decimal("10.000"),
                net_amount_paise=50000,
                normalized_unit_price_paise=5000,
                canonical_unit_key="1 l",
                is_comparable=True,
            )
        )
        db.commit()
    engine.dispose()

    monkeypatch.setattr(
        "app.api.routes.whatsapp.download_whatsapp_media",
        lambda **kw: (_png_bytes(), "image/png"),
    )

    wa_secret = "wa-test-secret-123"
    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-for-p4-automation",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage),
        rate_limit_enabled=False,
        notification_sweep_enabled=False,
        whatsapp_enabled=True,
        whatsapp_access_token="wa-token",
        whatsapp_verify_token="wa-verify-123",
        whatsapp_app_secret=wa_secret,
    )
    app = create_app(custom_settings=settings)
    with TestClient(app) as client:
        # 1. WhatsApp hub verification
        ver_ok = client.get(
            "/api/v1/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=wa-verify-123&hub.challenge=CHAL99"
        )
        assert ver_ok.status_code == 200
        assert ver_ok.text == "CHAL99"
        assert (
            client.get("/api/v1/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=bad&hub.challenge=X").status_code
            == 403
        )

        # 2. WhatsApp POST signature validation + intake + duplicate message dedup
        wa_payload = json.dumps(
            {
                "entry": [
                    {
                        "changes": [
                            {
                                "value": {
                                    "messages": [
                                        {
                                            "id": "wamid.abc123",
                                            "type": "image",
                                            "image": {"id": "media-1"},
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ]
            }
        ).encode("utf-8")
        bad_post = client.post(
            "/api/v1/webhooks/whatsapp",
            content=wa_payload,
            headers={"X-Hub-Signature-256": "sha256=deadbeef"},
        )
        assert bad_post.status_code == 403

        sig = "sha256=" + hmac.new(wa_secret.encode("utf-8"), wa_payload, hashlib.sha256).hexdigest()
        ok_post = client.post(
            "/api/v1/webhooks/whatsapp",
            content=wa_payload,
            headers={"X-Hub-Signature-256": sig},
        )
        assert ok_post.status_code == 200
        assert len(ok_post.json()["ingested_invoice_ids"]) == 1

        dup_post = client.post(
            "/api/v1/webhooks/whatsapp",
            content=wa_payload,
            headers={"X-Hub-Signature-256": sig},
        )
        assert dup_post.status_code == 200
        assert dup_post.json()["skipped_duplicates"] == 1

        # 3. Store A Khata aging, deduplicated reminders, digest, and smart reorder
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        login_a = client.post(
            "/api/v1/auth/login",
            json={"identifier": "p4_alpha", "password": "AlphaPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        csrf_a = login_a.json()["csrf_token"]

        aging = client.get("/api/v1/suppliers/khata-aging").json()
        assert aging["total_outstanding_paise"] == 50000
        assert aging["overdue_paise"] == 50000
        assert aging["aging_buckets"]["days_16_30_paise"] == 50000

        rem1 = client.post(
            "/api/v1/suppliers/khata-reminders/dispatch",
            headers={"X-CSRF-Token": csrf_a},
        ).json()
        assert rem1["sent_count"] == 1
        rem2 = client.post(
            "/api/v1/suppliers/khata-reminders/dispatch",
            headers={"X-CSRF-Token": csrf_a},
        ).json()
        assert rem2["sent_count"] == 0
        assert rem2["skipped_duplicates"] == 1

        digest = client.get("/api/v1/intelligence/weekly-digest").json()
        assert digest["outstanding_khata_paise"] == 50000
        assert "historical" in digest["disclaimer"].lower()

        reorders = client.get("/api/v1/intelligence/reorder-recommendations").json()
        assert reorders["auto_order_enabled"] is False
        assert len(reorders["items"]) >= 1
        assert reorders["items"][0]["confidence"] in ("HIGH", "MEDIUM", "LOW")

        # 4. Store B isolation: sees 0 Khata dues & 0 reorder items
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "p4_beta", "password": "BetaPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert client.get("/api/v1/suppliers/khata-aging").json()["total_outstanding_paise"] == 0
        assert len(client.get("/api/v1/intelligence/reorder-recommendations").json()["items"]) == 0
