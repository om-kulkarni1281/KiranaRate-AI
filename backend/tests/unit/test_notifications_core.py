"""Unit tests for Phase 5 alert engine, Telegram token linking, preferences, retries & recovery."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.models import (
    AlertTriggerType,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    NotificationFrequency,
    NotificationLog,
    NotificationPreference,
    NotificationStatus,
    PriceAlert,
    Product,
    Purchase,
    Supplier,
    TelegramLinkToken,
    User,
)
from app.providers.notifications import (
    MockNotificationProvider,
    NotificationError,
    sanitize_notification_error,
)
from app.services.alert_engine import evaluate_price_alerts_for_purchases
from app.services.notification_service import (
    compute_initial_schedule_utc,
    compute_retry_backoff_seconds,
    deliver_pending_notifications,
    enqueue_notifications_for_alerts,
    is_within_quiet_hours,
    recover_interrupted_notifications,
)
from app.services.telegram_linking import (
    consume_telegram_link_token,
    extract_link_token_from_text,
    hash_link_token,
    issue_telegram_link_token,
    verify_telegram_webhook_secret,
)

_IST = ZoneInfo("Asia/Kolkata")


def _seed_owner(db) -> User:
    user = User(
        username="owner",
        email="owner@kiranaiq.in",
        password_hash="hashed",
        role="ADMIN",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_posted_purchase(
    db,
    *,
    uid: str,
    product: Product,
    supplier: Supplier,
    purchase_date: date,
    qty: str,
    unit: str,
    norm_qty: str,
    net_paise: int,
    norm_price_paise: int,
    unit_key: str,
    is_comparable: bool = True,
) -> Purchase:
    inv = Invoice(
        invoice_uid=uid,
        source="web",
        image_path=f"{uid}.png",
        image_sha256=f"hash-{uid}".ljust(64, "0")[:64],
        mime_type="image/png",
        file_size_bytes=1200,
        status=InvoiceStatus.POSTED,
        supplier_id=supplier.id,
        invoice_number=f"INV-{uid}",
        invoice_date=purchase_date,
        total_paise=net_paise,
    )
    db.add(inv)
    db.flush()
    line = InvoiceLine(
        invoice_id=inv.id,
        line_number=1,
        raw_product_name=product.name,
        product_id=product.id,
        verified_quantity=Decimal(qty),
        verified_unit=unit,
        verified_line_total_paise=net_paise,
        is_verified=True,
    )
    db.add(line)
    db.flush()
    purchase = Purchase(
        invoice_id=inv.id,
        invoice_line_id=line.id,
        product_id=product.id,
        supplier_id=supplier.id,
        purchase_date=purchase_date,
        quantity=Decimal(qty),
        unit=unit,
        normalized_quantity=Decimal(norm_qty),
        net_amount_paise=net_paise,
        normalized_unit_price_paise=norm_price_paise,
        canonical_unit_key=unit_key,
        is_comparable=is_comparable,
        exclusion_reason=None if is_comparable else "Ambiguous container 'carton'.",
    )
    db.add(purchase)
    db.commit()
    db.refresh(purchase)
    return purchase


def test_telegram_linking_tokens_expiry_replay_and_webhook_secret(migrated_db_url: str) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    try:
        with SessionLocal() as db:
            owner = _seed_owner(db)
            token1, _ = issue_telegram_link_token(db, user_id=owner.id, ttl_minutes=15)
            token2, _ = issue_telegram_link_token(db, user_id=owner.id, ttl_minutes=15)

            assert token1.startswith("KRIQ_")
            assert token2.startswith("KRIQ_")
            assert extract_link_token_from_text(f"/start {token2}") == token2
            assert extract_link_token_from_text("hello") is None

            # Previous token was revoked when token2 was generated
            ok1, msg1, _ = consume_telegram_link_token(
                db, raw_token=token1, chat_id="12345", username="kiranashop"
            )
            assert not ok1
            assert "already been used" in msg1

            # Invalid token fails safely
            ok_bad, msg_bad, _ = consume_telegram_link_token(
                db, raw_token="KRIQ_nonexistent", chat_id="12345"
            )
            assert not ok_bad
            assert "Invalid" in msg_bad

            # Valid token succeeds and links chat_id + username
            ok2, _, linked_user = consume_telegram_link_token(
                db, raw_token=token2, chat_id="99887766", username="om_kirana"
            )
            assert ok2
            assert linked_user is not None
            assert linked_user.telegram_chat_id == "99887766"
            assert linked_user.telegram_username == "om_kirana"

            # Replaying consumed token2 fails
            ok_replay, msg_replay, _ = consume_telegram_link_token(
                db, raw_token=token2, chat_id="111111"
            )
            assert not ok_replay
            assert "already been used" in msg_replay

            # Expired token fails
            expired_tok, _ = issue_telegram_link_token(db, user_id=owner.id, ttl_minutes=15)
            rec = db.scalar(
                select(TelegramLinkToken).where(
                    TelegramLinkToken.token_hash == hash_link_token(expired_tok)
                )
            )
            assert rec is not None
            rec.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

            ok_exp, msg_exp, _ = consume_telegram_link_token(
                db, raw_token=expired_tok, chat_id="99887766"
            )
            assert not ok_exp
            assert "expired" in msg_exp.lower()

        # Webhook secret checks fail closed
        assert verify_telegram_webhook_secret(expected_secret="", header_secret="abc") is False
        assert verify_telegram_webhook_secret(expected_secret="sec-123", header_secret="") is False
        assert verify_telegram_webhook_secret(expected_secret="sec-123", header_secret="wrong") is False
        assert verify_telegram_webhook_secret(expected_secret="sec-123", header_secret="sec-123") is True
        assert "bot[redacted]" in sanitize_notification_error(
            "POST https://api.telegram.org/bot123456:ABCDef_SecretToken/sendMessage failed"
        )
    finally:
        engine.dispose()


def test_alert_generation_dedup_exclusions_and_historical_variance(migrated_db_url: str) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    cfg = Settings(v2_database_url=migrated_db_url, app_env="test")

    try:
        with SessionLocal() as db:
            _seed_owner(db)
            sup_a = Supplier(name="Shree Traders", normalized_name="shree traders", is_active=True)
            sup_b = Supplier(name="Patel Wholesale", normalized_name="patel wholesale", is_active=True)
            prod = Product(
                sku_code="SUG-1KG",
                name="Madhur Sugar",
                normalized_name="madhur sugar",
                category="Staples",
                pack_size_label="1 kg",
                pack_value=Decimal("1"),
                pack_unit="kg",
                canonical_unit_key="1000_g",
                is_active=True,
            )
            db.add_all([sup_a, sup_b, prod])
            db.commit()
            db.refresh(sup_a)
            db.refresh(sup_b)
            db.refresh(prod)

            p1 = _make_posted_purchase(
                db,
                uid="u-1",
                product=prod,
                supplier=sup_a,
                purchase_date=date(2026, 11, 20),
                qty="10",
                unit="kg",
                norm_qty="10",
                net_paise=46000,  # ₹46.00/kg
                norm_price_paise=4600,
                unit_key="1000_g",
            )
            # Ambiguous carton should never generate or trigger comparison alerts
            p_carton = _make_posted_purchase(
                db,
                uid="u-carton",
                product=prod,
                supplier=sup_b,
                purchase_date=date(2026, 11, 22),
                qty="1",
                unit="carton",
                norm_qty="1",
                net_paise=99000,
                norm_price_paise=99000,
                unit_key="carton",
                is_comparable=False,
            )
            p2 = _make_posted_purchase(
                db,
                uid="u-2",
                product=prod,
                supplier=sup_b,
                purchase_date=date(2026, 11, 25),
                qty="10",
                unit="kg",
                norm_qty="10",
                net_paise=50000,  # ₹50.00/kg (+8.70%)
                norm_price_paise=5000,
                unit_key="1000_g",
            )
            # Same-supplier spike (sup_a jumps from ₹46 to ₹55 vs peers avg)
            p3 = _make_posted_purchase(
                db,
                uid="u-3",
                product=prod,
                supplier=sup_a,
                purchase_date=date(2026, 11, 28),
                qty="5",
                unit="kg",
                norm_qty="5",
                net_paise=27500,  # ₹55.00/kg
                norm_price_paise=5500,
                unit_key="1000_g",
            )

            assert evaluate_price_alerts_for_purchases(db, purchase_ids=[p1.id, p_carton.id], cfg=cfg) == []

            alerts_p2 = evaluate_price_alerts_for_purchases(db, purchase_ids=[p2.id], cfg=cfg)
            assert len(alerts_p2) == 1
            a2 = alerts_p2[0]
            assert a2.alert_type == AlertTriggerType.SUPPLIER_GAP.value
            assert a2.high_supplier_id == sup_b.id
            assert a2.low_supplier_id == sup_a.id
            assert a2.price_diff_paise == 400
            assert a2.pct_diff == Decimal("8.70")
            assert "not guaranteed current supplier quotations" in a2.explanation

            # Re-evaluating the same purchase is strictly idempotent
            assert evaluate_price_alerts_for_purchases(db, purchase_ids=[p2.id], cfg=cfg) == []

            alerts_p3 = evaluate_price_alerts_for_purchases(db, purchase_ids=[p3.id], cfg=cfg)
            assert len(alerts_p3) == 1
            assert alerts_p3[0].high_unit_price_paise == 5500

            # Total unique alerts persisted = 2
            assert len(list(db.scalars(select(PriceAlert)).all())) == 2
    finally:
        engine.dispose()


def test_quiet_hours_preferences_backoff_retries_and_recovery(migrated_db_url: str) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    cfg = Settings(v2_database_url=migrated_db_url, app_env="test")

    try:
        with SessionLocal() as db:
            owner = _seed_owner(db)
            owner.telegram_chat_id = "777001"
            pref = NotificationPreference(
                user_id=owner.id,
                telegram_enabled=True,
                min_price_diff_pct=Decimal("2.00"),
                min_price_diff_paise=100,
                frequency=NotificationFrequency.IMMEDIATE.value,
                preferred_categories_json='["Staples"]',
                quiet_hours_enabled=True,
                quiet_hours_start="22:00",
                quiet_hours_end="07:00",
                timezone_name="Asia/Kolkata",
                max_alerts_per_day=10,
            )
            db.add(pref)

            sup_a = Supplier(name="Sup A", normalized_name="sup a", is_active=True)
            sup_b = Supplier(name="Sup B", normalized_name="sup b", is_active=True)
            staple = Product(
                sku_code="ATT-5KG",
                name="Chakki Atta",
                normalized_name="chakki atta",
                category="Staples",
                pack_size_label="5 kg",
                pack_value=Decimal("5"),
                pack_unit="kg",
                canonical_unit_key="5000_g",
                is_active=True,
            )
            snack = Product(
                sku_code="CHP-1",
                name="Masala Chips",
                normalized_name="masala chips",
                category="Snacks",
                pack_size_label="1 piece",
                pack_value=Decimal("1"),
                pack_unit="piece",
                canonical_unit_key="piece",
                is_active=True,
            )
            db.add_all([sup_a, sup_b, staple, snack])
            db.commit()

            # Check overnight quiet hours (23:30 IST -> inside; 07:05 IST -> outside)
            late_night_utc = datetime(2026, 11, 28, 23, 30, tzinfo=_IST).astimezone(timezone.utc)
            morning_utc = datetime(2026, 11, 29, 7, 5, tzinfo=_IST).astimezone(timezone.utc)
            assert is_within_quiet_hours(late_night_utc, pref) is True
            assert is_within_quiet_hours(morning_utc, pref) is False
            sched = compute_initial_schedule_utc(late_night_utc, pref)
            assert sched.astimezone(_IST).hour == 7
            assert sched.astimezone(_IST).minute == 0

            # Seed alerts (one in preferred category Staples, one excluded Snacks)
            pa1 = _make_posted_purchase(
                db, uid="qh-1", product=staple, supplier=sup_a, purchase_date=date(2026, 11, 20),
                qty="1", unit="pack", norm_qty="1", net_paise=21000, norm_price_paise=21000, unit_key="5000_g"
            )
            pa2 = _make_posted_purchase(
                db, uid="qh-2", product=staple, supplier=sup_b, purchase_date=date(2026, 11, 28),
                qty="1", unit="pack", norm_qty="1", net_paise=24000, norm_price_paise=24000, unit_key="5000_g"
            )
            sn1 = _make_posted_purchase(
                db, uid="sn-1", product=snack, supplier=sup_a, purchase_date=date(2026, 11, 20),
                qty="10", unit="piece", norm_qty="10", net_paise=10000, norm_price_paise=1000, unit_key="piece"
            )
            sn2 = _make_posted_purchase(
                db, uid="sn-2", product=snack, supplier=sup_b, purchase_date=date(2026, 11, 28),
                qty="10", unit="piece", norm_qty="10", net_paise=12000, norm_price_paise=1200, unit_key="piece"
            )
            alerts = evaluate_price_alerts_for_purchases(db, purchase_ids=[pa2.id, sn2.id], cfg=cfg)
            assert len(alerts) == 2

            # Only Staples alert gets queued because Snacks is filtered out by preferred_categories
            queued = enqueue_notifications_for_alerts(
                db, alert_ids=[a.id for a in alerts], cfg=cfg, now_utc=late_night_utc
            )
            assert len(queued) == 1
            log_id = queued[0].id
            assert queued[0].status == NotificationStatus.PENDING
            assert queued[0].next_retry_at is not None

            # Re-enqueueing does not create duplicates
            assert enqueue_notifications_for_alerts(
                db, alert_ids=[a.id for a in alerts], cfg=cfg, now_utc=morning_utc
            ) == []

        provider = MockNotificationProvider()
        # During quiet hours -> deferred, 0 delivered
        assert (
            deliver_pending_notifications(
                session_factory=SessionLocal,
                provider=provider,
                cfg=cfg,
                now_utc=late_night_utc,
            )
            == 0
        )
        assert len(provider.sent_messages) == 0

        # Morning arrives -> script transient retryable failure then success
        provider.enqueue_error(NotificationError("HTTP 429 rate limited", retryable=True))
        assert compute_retry_backoff_seconds(1, base_seconds=30) == 30
        assert compute_retry_backoff_seconds(2, base_seconds=30) == 60
        assert compute_retry_backoff_seconds(20, base_seconds=30) == 3600

        assert (
            deliver_pending_notifications(
                session_factory=SessionLocal,
                provider=provider,
                cfg=cfg,
                now_utc=morning_utc,
                backoff_base_seconds=5,
            )
            == 0
        )

        with SessionLocal() as db:
            row = db.scalar(select(NotificationLog).where(NotificationLog.id == log_id))
            assert row is not None
            assert row.status == NotificationStatus.PENDING
            assert row.attempt_count == 1
            assert row.locked_at is None
            assert "429" in (row.error_message or "")
            # Simulate worker crash lock before retry succeeds on recovery
            row.locked_at = morning_utc
            db.commit()
            assert recover_interrupted_notifications(db) == 1

        after_backoff = morning_utc + timedelta(seconds=10)
        delivered = deliver_pending_notifications(
            session_factory=SessionLocal,
            provider=provider,
            cfg=cfg,
            now_utc=after_backoff,
        )
        assert delivered == 1
        assert len(provider.sent_messages) == 1
        assert "Chakki Atta" in provider.sent_messages[0].text
        assert "not guaranteed current supplier quotations" in provider.sent_messages[0].text

        # Calling delivery again must NEVER resend a SENT notification
        assert (
            deliver_pending_notifications(
                session_factory=SessionLocal,
                provider=provider,
                cfg=cfg,
                now_utc=after_backoff + timedelta(minutes=5),
            )
            == 0
        )
        assert len(provider.sent_messages) == 1
    finally:
        engine.dispose()


def test_telegram_polling_links_valid_start_token_without_webhook(
    migrated_db_url: str, tmp_path: Path
) -> None:
    from types import SimpleNamespace
    from app.services.telegram_linking import poll_telegram_linking_updates_once

    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)

    with SessionLocal() as db:
        owner = User(
            username="poll_owner",
            email="poll@kiranaiq.in",
            password_hash="hash",
            role="STORE_OWNER",
            is_active=True,
        )
        db.add(owner)
        db.commit()
        db.refresh(owner)

        raw_token, _ = issue_telegram_link_token(db, user_id=owner.id, ttl_minutes=15)

        class FakeTelegramProvider:
            def fetch_recent_start_updates(self):
                return [
                    SimpleNamespace(
                        update_id=901,
                        chat_id="55443322",
                        username="kirana_live",
                        text=f"/start {raw_token}",
                    )
                ]

        linked = poll_telegram_linking_updates_once(db, provider=FakeTelegramProvider())
        assert linked == 1
        db.refresh(owner)
        assert owner.telegram_chat_id == "55443322"
        assert owner.telegram_username == "kirana_live"
    engine.dispose()


def test_telegram_provider_advances_offset_and_redacts_token_on_error(
    monkeypatch,
) -> None:
    import httpx
    import pytest
    from app.providers.notifications.base import NotificationError
    from app.providers.notifications.telegram import TelegramNotificationProvider

    seen_params: list[dict[str, object]] = []

    class FakeResp:
        status_code = 200

        def __init__(self, payload: dict[str, object]) -> None:
            self._payload = payload

        def json(self) -> dict[str, object]:
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, params=None):
            seen_params.append(dict(params or {}))
            if len(seen_params) == 1:
                return FakeResp(
                    {
                        "ok": True,
                        "result": [
                            {
                                "update_id": 500,
                                "message": {"chat": {"id": 123, "username": "u"}, "text": "/start abc"},
                            }
                        ],
                    }
                )
            raise httpx.ConnectError("failed https://api.telegram.org/bot999999:SUPERSECRET/getUpdates")

    monkeypatch.setattr(httpx, "Client", FakeClient)
    provider = TelegramNotificationProvider(bot_token="999999:SUPERSECRET")

    events = provider.fetch_recent_start_updates()
    assert len(events) == 1
    assert events[0].update_id == 500

    with pytest.raises(NotificationError) as exc_info:
        provider.fetch_recent_start_updates()
    assert seen_params[1]["offset"] == 501
    assert "SUPERSECRET" not in str(exc_info.value)
