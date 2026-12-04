"""End-to-end integration tests for Phase 5 Alerts, Notifications, Telegram Webhook & Preferences."""

from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.config import Settings
from app.main import create_app
from app.models import NotificationLog, NotificationStatus
from app.providers.notifications import MockNotificationProvider, NotificationError


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (100, 80), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _bootstrap_login(client: TestClient) -> str:
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "owner",
            "email": "owner@store.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    login = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "owner", "password": "Password123"},
    )
    return login.json()["csrf_token"]


def _post_verified_bill(
    client: TestClient,
    csrf: str,
    *,
    color: tuple[int, int, int],
    supplier_id: int,
    invoice_no: str,
    bill_date: date,
    product_id: int,
    qty: str,
    unit: str,
    total_paise: int,
) -> None:
    up = client.post(
        "/api/v1/invoices/upload",
        headers={"X-CSRF-Token": csrf},
        files={"file": (f"{invoice_no}.png", _png_bytes(color), "image/png")},
    )
    assert up.status_code == 201
    inv_id = up.json()["id"]
    detail = client.get(f"/api/v1/invoices/{inv_id}").json()

    res = client.post(
        f"/api/v1/invoices/{inv_id}/approve",
        headers={"X-CSRF-Token": csrf},
        json={
            "supplier_id": supplier_id,
            "invoice_number": invoice_no,
            "invoice_date": bill_date.isoformat(),
            "subtotal_paise": total_paise,
            "tax_paise": 0,
            "total_paise": total_paise,
            "lines": [
                {
                    "id": detail["lines"][0]["id"],
                    "line_number": 1,
                    "product_id": product_id,
                    "verified_quantity": qty,
                    "verified_unit": unit,
                    "verified_line_total_paise": total_paise,
                    "is_verified": True,
                }
            ],
        },
    )
    assert res.status_code == 200


def test_telegram_webhook_security_linking_test_and_secret_redaction(
    migrated_db_url: str, tmp_path: Path
) -> None:
    secret_token = "123456789:VERY_SECRET_BOT_TOKEN_NEVER_EXPOSE"
    webhook_secret = "whsec_very_secret_value_123"
    provider = MockNotificationProvider(bot_username="KiranaIQTestBot")
    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-at-least-32-chars-long",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage" / "invoices"),
        rate_limit_enabled=False,
        notification_provider="mock",
        telegram_bot_token=secret_token,
        telegram_webhook_secret=webhook_secret,
    )
    app = create_app(settings, custom_notification_provider=provider)

    with TestClient(app) as client:
        # Unauthenticated access rejected
        assert client.get("/api/v1/notifications/preferences").status_code == 401
        csrf = _bootstrap_login(client)

        # Fail-closed webhook checks
        bad_empty = client.post("/api/v1/webhooks/telegram", json={"update_id": 1})
        assert bad_empty.status_code == 401
        bad_wrong = client.post(
            "/api/v1/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
            json={"update_id": 1},
        )
        assert bad_wrong.status_code == 401

        # Preferences never expose bot token or webhook secret
        pref_res = client.get("/api/v1/notifications/preferences")
        assert pref_res.status_code == 200
        assert secret_token not in pref_res.text
        assert webhook_secret not in pref_res.text
        pref_data = pref_res.json()
        assert pref_data["telegram_connected"] is False
        assert pref_data["bot_token_configured"] is True
        assert pref_data["webhook_secret_configured"] is True

        # Sending test notification while unlinked fails with 400
        unlinked_test = client.post(
            "/api/v1/notifications/test",
            headers={"X-CSRF-Token": csrf},
        )
        assert unlinked_test.status_code == 400

        # Generate linking token and link via authorized webhook
        tok_res = client.post(
            "/api/v1/notifications/telegram/link-token",
            headers={"X-CSRF-Token": csrf},
        )
        assert tok_res.status_code == 200
        token = tok_res.json()["verification_token"]

        hook_ok = client.post(
            "/api/v1/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": webhook_secret},
            json={
                "update_id": 1001,
                "message": {
                    "chat": {"id": 55443322, "username": "kirana_owner"},
                    "text": f"/start {token}",
                },
            },
        )
        assert hook_ok.status_code == 200
        assert hook_ok.json()["linked"] is True

        # Replay of the same token via webhook fails safely
        hook_replay = client.post(
            "/api/v1/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": webhook_secret},
            json={
                "update_id": 1002,
                "message": {
                    "chat": {"id": 99999999, "username": "attacker"},
                    "text": f"/start {token}",
                },
            },
        )
        assert hook_replay.status_code == 200
        assert hook_replay.json()["linked"] is False

        # Test notification now succeeds and records NotificationLog
        test_res = client.post(
            "/api/v1/notifications/test",
            headers={"X-CSRF-Token": csrf},
        )
        assert test_res.status_code == 200
        assert test_res.json()["delivered"] is True
        assert test_res.json()["log"]["status"] == "SENT"
        assert "55443322" not in test_res.text
        assert "3322" in test_res.json()["log"]["recipient_masked"]

        # Update preferences & disconnect
        upd = client.put(
            "/api/v1/notifications/preferences",
            headers={"X-CSRF-Token": csrf},
            json={
                "telegram_enabled": True,
                "min_price_diff_pct": "3.50",
                "min_price_diff_paise": 200,
                "frequency": "HOURLY_DIGEST",
                "preferred_categories": ["Staples"],
                "quiet_hours_enabled": True,
                "quiet_hours_start": "22:00",
                "quiet_hours_end": "07:00",
                "max_alerts_per_day": 5,
            },
        )
        assert upd.status_code == 200
        assert upd.json()["frequency"] == "HOURLY_DIGEST"
        assert upd.json()["preferred_categories"] == ["Staples"]


def test_invoice_approval_triggers_alert_notification_and_manual_retry(
    migrated_db_url: str, tmp_path: Path
) -> None:
    provider = MockNotificationProvider(bot_username="KiranaIQTestBot")
    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-at-least-32-chars-long",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage" / "invoices"),
        rate_limit_enabled=False,
        notification_provider="mock",
        telegram_webhook_secret="sec-integration-123",
    )
    app = create_app(settings, custom_notification_provider=provider)

    with TestClient(app) as client:
        csrf = _bootstrap_login(client)
        # Link Telegram chat first
        tok = client.post(
            "/api/v1/notifications/telegram/link-token",
            headers={"X-CSRF-Token": csrf},
        ).json()["verification_token"]
        client.post(
            "/api/v1/webhooks/telegram",
            headers={"X-Telegram-Bot-Api-Secret-Token": "sec-integration-123"},
            json={
                "update_id": 2001,
                "message": {"chat": {"id": 88877766, "username": "store_admin"}, "text": f"/start {tok}"},
            },
        )

        # Create 2 suppliers + 1 product
        sup1 = client.post(
            "/api/v1/suppliers",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Balaji Traders"},
        ).json()["id"]
        sup2 = client.post(
            "/api/v1/suppliers",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Laxmi Distributors"},
        ).json()["id"]
        prod = client.post(
            "/api/v1/products",
            headers={"X-CSRF-Token": csrf},
            json={
                "sku_code": "SUG-MOD",
                "name": "Madhur Sugar",
                "category": "Staples",
                "pack_size_label": "1 kg",
                "pack_value": "1",
                "pack_unit": "kg",
            },
        ).json()["id"]

        today = date.today()
        # Invoice 1 at ₹46/kg
        _post_verified_bill(
            client,
            csrf,
            color=(10, 40, 80),
            supplier_id=sup1,
            invoice_no="BL-101",
            bill_date=today - timedelta(days=3),
            product_id=prod,
            qty="10",
            unit="kg",
            total_paise=46000,
        )

        # Script a permanent failure on next alert send, then post Invoice 2 at ₹52/kg
        provider.enqueue_error(NotificationError("Telegram chat temporarily unreachable", retryable=False))
        _post_verified_bill(
            client,
            csrf,
            color=(90, 20, 40),
            supplier_id=sup2,
            invoice_no="LX-202",
            bill_date=today,
            product_id=prod,
            qty="10",
            unit="kg",
            total_paise=52000,
        )

        alerts_res = client.get("/api/v1/alerts")
        assert alerts_res.status_code == 200
        alerts_body = alerts_res.json()
        assert alerts_body["total"] == 1
        alert = alerts_body["items"][0]
        assert alert["product_name"] == "Madhur Sugar"
        assert alert["high_supplier_name"] == "Laxmi Distributors"
        assert alert["low_supplier_name"] == "Balaji Traders"
        assert alert["latest_notification"]["status"] == "FAILED"

        # Acknowledge alert
        ack = client.patch(
            f"/api/v1/alerts/{alert['id']}/status",
            headers={"X-CSRF-Token": csrf},
            json={"status": "ACKNOWLEDGED"},
        )
        assert ack.status_code == 200
        assert ack.json()["status"] == "ACKNOWLEDGED"

        # Check logs & retry the failed alert delivery
        logs_res = client.get("/api/v1/notifications/logs?status=FAILED")
        assert logs_res.status_code == 200
        assert logs_res.json()["total"] == 1
        failed_log_id = logs_res.json()["items"][0]["id"]

        retry_res = client.post(
            f"/api/v1/notifications/logs/{failed_log_id}/retry",
            headers={"X-CSRF-Token": csrf},
        )
        assert retry_res.status_code == 200

        # Confirm BackgroundTask delivered it cleanly
        with app.state.session_factory() as db:
            final_log = db.scalar(select(NotificationLog).where(NotificationLog.id == failed_log_id))
            assert final_log is not None
            assert final_log.status == NotificationStatus.SENT


def test_telegram_bill_by_photo_ingests_and_scans_invoice(
    migrated_db_url: str,
    tmp_path: Path,
) -> None:
    from app.models import Invoice, InvoiceStatus
    from app.providers.notifications.base import NotificationMessage, NotificationSendResult, TelegramUpdateEvent
    from app.services.telegram_linking import process_telegram_updates_once

    class _FakeTelegramPhotoProvider:
        def __init__(self, img_bytes: bytes) -> None:
            self._img_bytes = img_bytes
            self.sent: list[NotificationMessage] = []

        def fetch_recent_start_updates(self) -> list[TelegramUpdateEvent]:
            return [
                TelegramUpdateEvent(
                    update_id=9001,
                    chat_id="5551234",
                    username="kirana_owner",
                    text="bill photo",
                    photo_file_id="FILE_ID_123",
                )
            ]

        def download_file_bytes(
            self,
            file_id: str,
            *,
            max_bytes: int = 10 * 1024 * 1024,
            fallback_mime_type: str | None = None,
        ) -> tuple[bytes, str]:
            assert file_id == "FILE_ID_123"
            return self._img_bytes, "image/png"

        def send_message(self, message: NotificationMessage) -> NotificationSendResult:
            self.sent.append(message)
            return NotificationSendResult(external_message_id="tg:ack1", provider_label="telegram")

    settings = Settings(
        app_env="test",
        secret_key="tg-photo-test-secret-key-at-least-32-chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    photo_provider = _FakeTelegramPhotoProvider(_png_bytes((77, 88, 99)))

    with TestClient(app) as client:
        _bootstrap_login(client)
        from app.models import User

        with app.state.session_factory() as db:
            owner = db.scalar(select(User).where(User.username == "owner"))
            assert owner is not None
            owner.telegram_chat_id = "5551234"
            db.commit()

        with app.state.session_factory() as db:
            linked, ingested = process_telegram_updates_once(
                db,
                provider=photo_provider,
                session_factory=app.state.session_factory,
                storage_dir=settings.storage_path,
                extractor=app.state.extractor,
                max_upload_bytes=settings.max_upload_size_mb * 1024 * 1024,
            )
            assert linked == 0
            assert ingested == 1

            inv = db.scalar(select(Invoice).where(Invoice.source == "TELEGRAM"))
            assert inv is not None
            assert inv.status == InvoiceStatus.PENDING_REVIEW
            assert inv.source_ref == "tg:5551234:9001"
            assert len(photo_provider.sent) == 1
            assert "Bill Received" in photo_provider.sent[0].text

            # Re-running the same update_id is skipped cleanly (duplicate guard)
            linked2, ingested2 = process_telegram_updates_once(
                db,
                provider=photo_provider,
                session_factory=app.state.session_factory,
                storage_dir=settings.storage_path,
                extractor=app.state.extractor,
                max_upload_bytes=settings.max_upload_size_mb * 1024 * 1024,
            )
            assert (linked2, ingested2) == (0, 0)

            # /start, plain text ("hello"), and unsupported attachments get helpful replies
            class _FakeTextAndUnsupportedProvider:
                def __init__(self) -> None:
                    self.sent: list[NotificationMessage] = []

                def fetch_recent_start_updates(self) -> list[TelegramUpdateEvent]:
                    return [
                        TelegramUpdateEvent(update_id=9101, chat_id="9990001", username="newuser", text="/start"),
                        TelegramUpdateEvent(update_id=9102, chat_id="5551234", username="kirana_owner", text="hello"),
                        TelegramUpdateEvent(
                            update_id=9103,
                            chat_id="5551234",
                            username="kirana_owner",
                            text="",
                            has_unsupported_attachment=True,
                        ),
                    ]

                def send_message(self, message: NotificationMessage) -> NotificationSendResult:
                    self.sent.append(message)
                    return NotificationSendResult(external_message_id="tg:r1", provider_label="telegram")

            misc_provider = _FakeTextAndUnsupportedProvider()
            process_telegram_updates_once(
                db,
                provider=misc_provider,
                session_factory=app.state.session_factory,
                storage_dir=settings.storage_path,
                extractor=app.state.extractor,
                max_upload_bytes=settings.max_upload_size_mb * 1024 * 1024,
            )
            assert len(misc_provider.sent) == 3
            assert "Welcome to KiranaIQ AI" in misc_provider.sent[0].text
            assert "Send a bill photo or PDF" in misc_provider.sent[1].text
            assert "Unsupported file type" in misc_provider.sent[2].text
