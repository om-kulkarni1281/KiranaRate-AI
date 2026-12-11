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


def test_super_admin_separated_from_store_telegram_linking(tmp_path: Path) -> None:
    from app.core.database import Base
    from app.core.security import hash_password
    from app.main import create_app
    from app.models import Store
    from app.services.telegram_linking import get_active_owner_and_preference, issue_telegram_link_token

    db_file = tmp_path / "sep.db"
    cfg = Settings(
        v2_database_url=f"sqlite:///{db_file.as_posix()}",
        v2_storage_dir=str(tmp_path / "vault"),
        secret_key="super-secret-separation-key",
        rate_limit_enabled=False,
        telegram_bot_username="KiranaIQ_Omkulkarni_bot",
    )
    eng = build_engine(cfg.v2_database_url)
    Base.metadata.create_all(eng)
    sf = build_session_factory(eng)
    app = create_app(cfg)
    client = TestClient(app)

    with sf() as db:
        sa_store = Store(name="Platform Store", owner_name="Platform Admin", is_active=True)
        owner_store = Store(name="Real Kirana Store", owner_name="Real Owner", is_active=True)
        db.add_all([sa_store, owner_store])
        db.flush()

        sa = User(
            username="platform_sa",
            email="platform_sa@example.com",
            owner_name="Platform Admin",
            role="SUPER_ADMIN",
            store_id=sa_store.id,
            password_hash=hash_password("SuperPass!123"),
            is_active=True,
            telegram_chat_id="999888777",
        )
        owner = User(
            username="real_owner",
            email="real_owner@example.com",
            owner_name="Real Owner",
            role="STORE_OWNER",
            store_id=owner_store.id,
            password_hash=hash_password("OwnerPass!123"),
            is_active=True,
        )
        db.add_all([sa, owner])
        db.commit()
        sa_id = sa.id
        owner_store_id = owner_store.id

        # issue_telegram_link_token + consume_telegram_link_token blocks SUPER_ADMIN
        sa_raw_tok, _ = issue_telegram_link_token(db, user_id=sa_id, ttl_minutes=10)
        ok, msg, linked = consume_telegram_link_token(
            db, raw_token=sa_raw_tok, chat_id="123456789", username="sa_tg"
        )
        assert ok is False
        assert "Super Admin" in msg
        assert linked is None

        # get_active_owner_and_preference with store_id=None excludes SUPER_ADMIN
        picked = get_active_owner_and_preference(db, cfg, store_id=None)
        assert picked is not None
        assert picked[0].role == "STORE_OWNER"
        assert picked[0].store_id == owner_store_id

    # Login as SUPER_ADMIN
    login_sa = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": _csrf(client)},
        json={"identifier": "platform_sa", "password": "SuperPass!123"},
    )
    assert login_sa.status_code == 200
    csrf_sa = _csrf(client)

    # Super Admin can operate admin panel without needing Telegram link
    assert client.get("/api/v1/super-admin/overview").status_code == 200
    assert client.get("/api/v1/super-admin/telegram").status_code == 200

    # Super Admin cannot generate store-level Telegram link token or verify updates
    gen_res = client.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": csrf_sa},
    )
    assert gen_res.status_code == 403

    verify_res = client.post(
        "/api/v1/notifications/telegram/verify-updates",
        headers={"X-CSRF-Token": csrf_sa},
    )
    assert verify_res.status_code == 403

    # Super Admin CAN safely disconnect an existing legacy Telegram link
    del_res = client.delete(
        "/api/v1/notifications/telegram/link",
        headers={"X-CSRF-Token": csrf_sa},
    )
    assert del_res.status_code == 200
    assert del_res.json()["telegram_connected"] is False

    # Admin panel continues working with no Telegram link
    assert client.get("/api/v1/super-admin/overview").status_code == 200

    # Store Owner can still connect, disconnect, and relink Telegram
    login_owner = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": _csrf(client)},
        json={"identifier": "real_owner", "password": "OwnerPass!123"},
    )
    assert login_owner.status_code == 200
    csrf_owner = _csrf(client)
    tok_res = client.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert tok_res.status_code == 200
    raw_owner_tok = tok_res.json()["verification_token"]
    assert tok_res.json()["deep_link_url"] == f"https://t.me/KiranaIQ_Omkulkarni_bot?start={raw_owner_tok}"

    with sf() as db:
        ok, _, linked_owner = consume_telegram_link_token(
            db, raw_token=raw_owner_tok, chat_id="555000111", username="real_owner_tg"
        )
        assert ok is True
        assert linked_owner is not None
        assert linked_owner.store_id == owner_store_id

    # Disconnect and relink for Store Owner
    unlink_owner = client.delete(
        "/api/v1/notifications/telegram/link",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert unlink_owner.status_code == 200
    assert unlink_owner.json()["telegram_connected"] is False

    tok_res2 = client.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert tok_res2.status_code == 200
    with sf() as db:
        ok2, _, linked_owner2 = consume_telegram_link_token(
            db,
            raw_token=tok_res2.json()["verification_token"],
            chat_id="555000222",
            username="real_owner_tg2",
        )
        assert ok2 is True
        assert linked_owner2 is not None
        assert linked_owner2.telegram_chat_id == "555000222"

    eng.dispose()


def test_first_login_telegram_onboarding_lifecycle(tmp_path: Path) -> None:
    from app.core.database import Base
    from app.main import create_app
    from app.models import Store

    db_file = tmp_path / "onboarding.db"
    cfg = Settings(
        v2_database_url=f"sqlite:///{db_file.as_posix()}",
        v2_storage_dir=str(tmp_path / "vault"),
        secret_key="first-login-onboarding-secret",
        rate_limit_enabled=False,
        allow_self_registration=True,
        telegram_bot_username="KiranaIQ_Omkulkarni_bot",
    )
    eng = build_engine(cfg.v2_database_url)
    Base.metadata.create_all(eng)
    app = create_app(cfg)

    # Seed an existing ADMIN and SUPER_ADMIN who should never see the Store Owner popup
    with build_session_factory(eng)() as db:
        from app.core.security import hash_password

        s0 = Store(name="Existing Store", owner_name="Existing Admin", is_active=True)
        db.add(s0)
        db.flush()
        db.add_all(
            [
                User(
                    username="existing_admin",
                    email="existing@example.com",
                    owner_name="Existing Admin",
                    role="ADMIN",
                    store_id=s0.id,
                    password_hash=hash_password("ExistingPass123"),
                    is_active=True,
                ),
                User(
                    username="platform_admin",
                    email="sa@example.com",
                    owner_name="Platform SA",
                    role="SUPER_ADMIN",
                    store_id=s0.id,
                    password_hash=hash_password("SuperPass123"),
                    is_active=True,
                ),
            ]
        )
        db.commit()

    # 1. Existing ADMIN and SUPER_ADMIN never get show_telegram_onboarding_modal=True
    for ident, pwd in [("existing_admin", "ExistingPass123"), ("platform_admin", "SuperPass123")]:
        c = TestClient(app)
        assert (
            c.post(
                "/api/v1/auth/login",
                headers={"X-CSRF-Token": _csrf(c)},
                json={"identifier": ident, "password": pwd},
            ).status_code
            == 200
        )
        pref = c.get("/api/v1/notifications/preferences").json()
        assert pref["show_telegram_onboarding_modal"] is False

    # 2. New Store Owner A: registers -> first login shows modal -> Do This Later persists across refreshes & 2nd login
    c_a = TestClient(app)
    reg_a = c_a.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": _csrf(c_a)},
        json={
            "store_name": "Asha Kirana",
            "owner_name": "Asha",
            "username": "asha_owner",
            "email": "asha@example.com",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert reg_a.status_code == 201
    assert (
        c_a.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(c_a)},
            json={"identifier": "asha_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    pref_a1 = c_a.get("/api/v1/notifications/preferences").json()
    assert pref_a1["show_telegram_onboarding_modal"] is True
    assert pref_a1["telegram_onboarding_deferred"] is False

    # Simulated page refresh still shows modal until deferred or linked
    assert c_a.get("/api/v1/notifications/preferences").json()["show_telegram_onboarding_modal"] is True

    # Click "Do This Later"
    defer_res = c_a.post(
        "/api/v1/notifications/telegram/onboarding/defer",
        headers={"X-CSRF-Token": _csrf(c_a)},
    )
    assert defer_res.status_code == 200
    assert defer_res.json()["show_telegram_onboarding_modal"] is False
    assert defer_res.json()["telegram_onboarding_deferred"] is True

    # Subsequent login never forces popup again
    c_a2 = TestClient(app)
    assert (
        c_a2.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(c_a2)},
            json={"identifier": "asha_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    pref_a2 = c_a2.get("/api/v1/notifications/preferences").json()
    assert pref_a2["show_telegram_onboarding_modal"] is False
    assert pref_a2["telegram_onboarding_deferred"] is True

    # 3. New Store Owner B: registers -> first login shows modal -> links Telegram -> modal never appears again
    c_b = TestClient(app)
    assert (
        c_b.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": _csrf(c_b)},
            json={
                "store_name": "Bharat Mart",
                "owner_name": "Bharat",
                "username": "bharat_owner",
                "email": "bharat@example.com",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        ).status_code
        == 201
    )
    assert (
        c_b.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": _csrf(c_b)},
            json={"identifier": "bharat_owner", "password": "StrongPassword123"},
        ).status_code
        == 200
    )
    assert c_b.get("/api/v1/notifications/preferences").json()["show_telegram_onboarding_modal"] is True
    tok_b = c_b.post(
        "/api/v1/notifications/telegram/link-token",
        headers={"X-CSRF-Token": _csrf(c_b)},
    ).json()["verification_token"]

    with build_session_factory(eng)() as db:
        ok_b, _, _ = consume_telegram_link_token(
            db, raw_token=tok_b, chat_id="777111222", username="bharat_tg"
        )
        assert ok_b is True

    pref_b_linked = c_b.get("/api/v1/notifications/preferences").json()
    assert pref_b_linked["telegram_connected"] is True
    assert pref_b_linked["show_telegram_onboarding_modal"] is False
    assert pref_b_linked["telegram_onboarding_deferred"] is False

    eng.dispose()
