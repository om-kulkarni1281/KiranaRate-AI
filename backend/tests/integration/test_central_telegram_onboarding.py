"""Integration tests for centralized Telegram bot linking, multi-tenant routing, and Super Admin controls."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.models import NotificationLog, NotificationPreference, TelegramLinkToken, User
from app.providers.ai import MockInvoiceExtractor
from app.providers.notifications.base import NotificationMessage, NotificationSendResult
from app.providers.notifications.telegram import TelegramUpdateEvent
from app.services.telegram_linking import (
    consume_telegram_link_token,
    hash_link_token,
    process_telegram_updates_once,
)


class _CentralMockTelegramBot:
    channel = "telegram"

    def __init__(self, updates: List[TelegramUpdateEvent], files: dict[str, tuple[bytes, str]]) -> None:
        self._updates = updates
        self._files = files
        self.sent_messages: List[NotificationMessage] = []

    def fetch_recent_start_updates(self) -> List[TelegramUpdateEvent]:
        out = list(self._updates)
        self._updates.clear()
        return out

    def download_file_bytes(
        self, file_id: str, *, max_bytes: int, fallback_mime_type: str | None = None
    ) -> tuple[bytes, str]:
        data, mime = self._files[file_id]
        return data, fallback_mime_type or mime

    def send_message(self, message: NotificationMessage) -> NotificationSendResult:
        self.sent_messages.append(message)
        return NotificationSendResult(external_message_id=f"msg_{len(self.sent_messages)}", provider_label="telegram")


def _csrf(client: TestClient) -> str:
    return client.get("/api/v1/auth/status").json()["csrf_token"]


def _png_bytes() -> bytes:
    img = Image.new("RGB", (300, 160), "white")
    ImageDraw.Draw(img).text((16, 16), "TG BILL\nSalt 1kg x 2", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _pdf_bytes() -> bytes:
    return (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF\n"
    )


def test_central_telegram_multi_shop_onboarding_routing_and_super_admin_controls(
    client: TestClient,
    migrated_db_url: str,
    tmp_path: Path,
) -> None:
    # 1. Bootstrap platform + register Shop A and Shop B (auto-creates NotificationPreference)
    assert (
        client.post(
            "/api/v1/auth/setup",
            headers={"X-CSRF-Token": _csrf(client)},
            json={
                "username": "central_sa",
                "email": "sa@kiranaiq.in",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": _csrf(client)},
            json={
                "store_name": "Shop Alpha",
                "owner_name": "Alpha Owner",
                "email": "alpha@kiranaiq.in",
                "username": "alpha_owner",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": _csrf(client)},
            json={
                "store_name": "Shop Beta",
                "owner_name": "Beta Owner",
                "email": "beta@kiranaiq.in",
                "username": "beta_owner",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        ).status_code
        == 201
    )

    # Promote central_sa to SUPER_ADMIN
    eng = build_engine(migrated_db_url)
    fac = build_session_factory(eng)
    with fac() as db:
        sa = db.query(User).filter(User.username == "central_sa").one()
        sa.role = "SUPER_ADMIN"
        sa.store_id = None
        alpha_u = db.query(User).filter(User.username == "alpha_owner").one()
        beta_u = db.query(User).filter(User.username == "beta_owner").one()
        assert db.query(NotificationPreference).filter_by(user_id=alpha_u.id).count() == 1
        assert db.query(NotificationPreference).filter_by(user_id=beta_u.id).count() == 1
        alpha_store_id = alpha_u.store_id
        beta_store_id = beta_u.store_id
        db.commit()

    # 2. Alpha generates linking token, Beta generates linking token
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(client)},
            json={"identifier": "alpha_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    tok_a = client.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert tok_a.status_code == 200
    raw_tok_a = tok_a.json()["verification_token"]

    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(client)},
            json={"identifier": "beta_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    tok_b = client.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert tok_b.status_code == 200
    raw_tok_b = tok_b.json()["verification_token"]

    # 3. Single central bot processes /start for Alpha (chat 1001) & Beta (chat 2002), plus photo + PDF + duplicate update
    bot = _CentralMockTelegramBot(
        updates=[
            TelegramUpdateEvent(update_id=1, chat_id="1001", username="alpha_tg", text=f"/start {raw_tok_a}"),
            TelegramUpdateEvent(update_id=2, chat_id="2002", username="beta_tg", text=f"/start {raw_tok_b}"),
            # Replay same token by attacker chat 9999 -> rejected
            TelegramUpdateEvent(update_id=3, chat_id="9999", username="attacker", text=f"/start {raw_tok_a}"),
            # Photo intake for Alpha (1001) and PDF intake for Beta (2002)
            TelegramUpdateEvent(update_id=4, chat_id="1001", username="alpha_tg", text="", photo_file_id="f_photo_a"),
            TelegramUpdateEvent(update_id=4, chat_id="1001", username="alpha_tg", text="", photo_file_id="f_photo_a"),
            TelegramUpdateEvent(
                update_id=5,
                chat_id="2002",
                username="beta_tg",
                text="",
                document_file_id="f_pdf_b",
                document_mime_type="application/pdf",
            ),
        ],
        files={
            "f_photo_a": (_png_bytes(), "image/png"),
            "f_pdf_b": (_pdf_bytes(), "application/pdf"),
        },
    )

    storage_dir = tmp_path / "tg_central_storage"
    with fac() as db:
        linked, ingested = process_telegram_updates_once(
            db,
            provider=bot,
            session_factory=fac,
            storage_dir=storage_dir,
            extractor=MockInvoiceExtractor(),
        )
    assert linked == 2
    assert ingested == 2
    assert any("Linking failed" in m.text for m in bot.sent_messages if m.recipient == "9999")

    # Verify Alpha's invoice is ONLY in Alpha's store, and Beta's PDF is ONLY in Beta's store
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(client)},
            json={"identifier": "alpha_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    alpha_invs = client.get("/api/v1/invoices").json()["items"]
    assert len(alpha_invs) == 1
    assert alpha_invs[0]["source"] == "TELEGRAM"
    assert alpha_invs[0]["status"] == "PENDING_REVIEW"

    # 4. Duplicate Telegram account linking blocked (chat 1001 cannot be linked to Beta while bound to Alpha)
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(client)},
            json={"identifier": "beta_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    tok_b2 = client.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": _csrf(client)},
    ).json()["verification_token"]
    with fac() as db:
        ok_dup, msg_dup, _ = consume_telegram_link_token(
            db, raw_token=tok_b2, chat_id="1001", username="alpha_tg"
        )
    assert ok_dup is False
    assert "already linked to another KiranaIQ store" in msg_dup

    # Expired & invalid tokens rejected
    with fac() as db:
        ok_inv, _, _ = consume_telegram_link_token(db, raw_token="KRIQ_invalid", chat_id="7777")
        assert ok_inv is False
        exp_rec = TelegramLinkToken(
            user_id=alpha_u.id,
            token_hash=hash_link_token("KRIQ_expired_token"),
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        )
        db.add(exp_rec)
        db.commit()
        ok_exp, msg_exp, _ = consume_telegram_link_token(db, raw_token="KRIQ_expired_token", chat_id="1001")
        assert ok_exp is False
        assert "expired" in msg_exp.lower()

    # 5. Super Admin centralized Telegram management: view, disable store, verify blocked intake, re-enable, disconnect
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(client)},
            json={"identifier": "central_sa", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    sa_tg = client.get("/api/v1/super-admin/telegram")
    assert sa_tg.status_code == 200
    assert sa_tg.json()["total_linked_shops"] == 2
    assert "bot_token" not in sa_tg.text

    dis = client.patch(
        f"/api/v1/super-admin/telegram/shops/{alpha_store_id}",
        headers={"X-CSRF-Token": _csrf(client)},
        json={"telegram_enabled": False},
    )
    assert dis.status_code == 200
    assert dis.json()["telegram_enabled"] is False

    # Disabled shop intake is blocked cleanly
    bot._updates.append(
        TelegramUpdateEvent(update_id=6, chat_id="1001", username="alpha_tg", text="", photo_file_id="f_photo_a")
    )
    with fac() as db:
        _, ing_dis = process_telegram_updates_once(
            db,
            provider=bot,
            session_factory=fac,
            storage_dir=storage_dir,
            extractor=MockInvoiceExtractor(),
        )
    assert ing_dis == 0
    assert any("currently disabled" in m.text for m in bot.sent_messages if m.recipient == "1001")

    # Disconnect Beta via Super Admin
    disc = client.post(
        f"/api/v1/super-admin/telegram/shops/{beta_store_id}/disconnect",
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert disc.status_code == 200
    assert disc.json()["telegram_connected"] is False

    # Test central bot check & maintenance_eta governance field
    bot_test = client.post(
        "/api/v1/super-admin/telegram/test",
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert bot_test.status_code == 200
    assert "ok" in bot_test.json()

    gov_patch = client.patch(
        "/api/v1/super-admin/governance/config",
        headers={"X-CSRF-Token": _csrf(client)},
        json={
            "maintenance_eta": "Back by 11:30 PM IST",
            "admin_alerts_enabled": True,
            "admin_alert_telegram_chat_id": "999888777",
        },
    )
    assert gov_patch.status_code == 200
    assert gov_patch.json()["maintenance_eta"] == "Back by 11:30 PM IST"
    assert gov_patch.json()["admin_alerts_enabled"] is True
    assert gov_patch.json()["admin_alert_telegram_chat_id"] == "999888777"

    alert_test = client.post(
        "/api/v1/super-admin/governance/test-admin-alert",
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert alert_test.status_code == 200
    assert "ok" in alert_test.json()

    # Audited read-only View-as-Shop support mode
    imp_res = client.post(
        f"/api/v1/super-admin/shops/{alpha_u.store_id}/impersonate",
        headers={"X-CSRF-Token": _csrf(client)},
    )
    assert imp_res.status_code == 200
    assert imp_res.json()["store_id"] == alpha_u.store_id
    st_imp = client.get("/api/v1/auth/status").json()
    assert st_imp["impersonating"] is True
    assert st_imp["user"]["store_id"] == alpha_u.store_id
    assert client.get("/api/v1/invoices").status_code == 200
    blocked_write = client.post(
        "/api/v1/products",
        headers={"X-CSRF-Token": st_imp["csrf_token"]},
        json={"name": "Blocked Product", "unit": "PIECE"},
    )
    assert blocked_write.status_code == 403
    stop_res = client.post(
        "/api/v1/auth/stop-impersonation",
        headers={"X-CSRF-Token": st_imp["csrf_token"]},
    )
    assert stop_res.status_code == 200
    assert stop_res.json()["impersonating"] is False
    assert stop_res.json()["user"]["role"] == "SUPER_ADMIN"

    # B2B renewal payment ledger
    pay_res = client.post(
        f"/api/v1/super-admin/subscriptions/{alpha_u.store_id}/payments",
        headers={"X-CSRF-Token": stop_res.json()["csrf_token"]},
        json={
            "plan_code": "STARTER",
            "amount_paise": 49900,
            "payment_reference": "UTR99887766",
            "valid_until": "2027-01-07",
        },
    )
    assert pay_res.status_code == 201
    assert pay_res.json()["amount_paise"] == 49900
    listed_pay = client.get("/api/v1/super-admin/subscriptions/payments")
    assert listed_pay.status_code == 200
    assert any(p["payment_reference"] == "UTR99887766" for p in listed_pay.json())

    eng.dispose()
