"""Comprehensive tests for secure OTP-based forgot-password and session invalidation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import Base
from app.core.security import login_lockout, rate_limiter, verify_password
from app.main import create_app
from app.models import PasswordResetOtp, User
from app.services.email_service import EmailConfigurationError, EmailDeliveryError


class _FakeEmailProvider:
    def __init__(self, *, configured: bool = True, fail_mode: str | None = None) -> None:
        self.configured = configured
        self.fail_mode = fail_mode
        self.sent: list[dict[str, object]] = []

    def is_configured(self) -> bool:
        return self.configured

    def send_password_reset_otp(
        self,
        *,
        to_email: str,
        recipient_name: str,
        otp_code: str,
        ttl_minutes: int,
    ) -> None:
        if self.fail_mode == "config":
            raise EmailConfigurationError("SMTP not configured")
        if self.fail_mode == "delivery":
            raise EmailDeliveryError("SMTP timeout")
        self.sent.append(
            {
                "to_email": to_email,
                "recipient_name": recipient_name,
                "otp_code": otp_code,
                "ttl_minutes": ttl_minutes,
            }
        )


def _build_test_app(tmp_path: Path, email_provider: _FakeEmailProvider):
    rate_limiter.reset()
    login_lockout.reset()
    db_file = tmp_path / "otp_test.db"
    cfg = Settings(
        app_env="test",
        secret_key="test-secret-key-for-otp-reset-suite-1234567890",
        v2_database_url=f"sqlite:///{db_file.as_posix()}",
        v2_storage_dir=str(tmp_path / "storage"),
        ai_provider="mock",
        notification_provider="mock",
        notification_sweep_enabled=False,
        rate_limit_enabled=True,
        rate_limit_auth_per_minute=20,
        password_reset_otp_ttl_minutes=10,
        password_reset_resend_cooldown_seconds=60,
        password_reset_max_attempts=5,
    )
    app = create_app(custom_settings=cfg, custom_email_provider=email_provider)
    Base.metadata.create_all(bind=app.state.engine)
    return app


def _csrf_headers(client: TestClient) -> dict[str, str]:
    res = client.get("/api/v1/auth/status")
    assert res.status_code == 200
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def _setup_admin(client: TestClient) -> dict[str, str]:
    headers = _csrf_headers(client)
    res = client.post(
        "/api/v1/auth/setup",
        headers=headers,
        json={
            "username": "owner_admin",
            "email": "owner@kiranaiq.in",
            "password": "OldPassword1",
            "confirm_password": "OldPassword1",
        },
    )
    assert res.status_code == 201
    return _csrf_headers(client)


def test_forgot_password_full_flow_invalidates_sessions_and_replaces_password(tmp_path: Path) -> None:
    mailer = _FakeEmailProvider()
    app = _build_test_app(tmp_path, mailer)

    with TestClient(app) as client_existing_session, TestClient(app) as client_recovery:
        # 1. Initial admin setup & existing authenticated session
        h1 = _setup_admin(client_existing_session)
        login_res = client_existing_session.post(
            "/api/v1/auth/login",
            headers=h1,
            json={"identifier": "owner@kiranaiq.in", "password": "OldPassword1"},
        )
        assert login_res.status_code == 200
        assert client_existing_session.get("/api/v1/auth/me").status_code == 200

        # 2. Unknown email returns identical generic message without sending email
        h2 = _csrf_headers(client_recovery)
        unknown_res = client_recovery.post(
            "/api/v1/auth/forgot-password",
            headers=h2,
            json={"email": "nobody@kiranaiq.in"},
        )
        assert unknown_res.status_code == 200
        assert unknown_res.json()["message"] == (
            "If an account with that email exists, a 6-digit verification code has been sent."
        )
        assert len(mailer.sent) == 0

        # 3. Registered email sends 6-digit OTP, never leaks OTP in response or DB plaintext
        known_res = client_recovery.post(
            "/api/v1/auth/forgot-password",
            headers=h2,
            json={"email": "owner@kiranaiq.in"},
        )
        assert known_res.status_code == 200
        assert known_res.json() == unknown_res.json()
        assert len(mailer.sent) == 1
        otp_code = str(mailer.sent[0]["otp_code"])
        assert len(otp_code) == 6 and otp_code.isdigit()
        assert otp_code not in known_res.text

        with app.state.session_factory() as db:
            otp_row = db.scalar(select(PasswordResetOtp))
            assert otp_row is not None
            assert otp_row.otp_hash != otp_code
            assert otp_code not in otp_row.otp_hash

        # 4. Verify OTP succeeds and issues reset_token
        verify_res = client_recovery.post(
            "/api/v1/auth/verify-reset-otp",
            headers=h2,
            json={"email": "owner@kiranaiq.in", "otp": otp_code},
        )
        assert verify_res.status_code == 200
        reset_token = verify_res.json()["reset_token"]
        assert verify_res.json()["verified"] is True
        assert reset_token

        # 5. Complete password reset
        reset_res = client_recovery.post(
            "/api/v1/auth/reset-password",
            headers=h2,
            json={
                "email": "owner@kiranaiq.in",
                "reset_token": reset_token,
                "new_password": "NewStrongPass9",
                "confirm_password": "NewStrongPass9",
            },
        )
        assert reset_res.status_code == 200

        # 6. Existing session is invalidated immediately via session_version bump
        assert client_existing_session.get("/api/v1/auth/me").status_code == 401

        # 7. OTP and reset_token cannot be reused
        h3 = _csrf_headers(client_recovery)
        reuse_verify = client_recovery.post(
            "/api/v1/auth/verify-reset-otp",
            headers=h3,
            json={"email": "owner@kiranaiq.in", "otp": otp_code},
        )
        assert reuse_verify.status_code == 400

        reuse_reset = client_recovery.post(
            "/api/v1/auth/reset-password",
            headers=h3,
            json={
                "email": "owner@kiranaiq.in",
                "reset_token": reset_token,
                "new_password": "AnotherPass9",
                "confirm_password": "AnotherPass9",
            },
        )
        assert reuse_reset.status_code == 400

        # 8. Old password rejected, new password succeeds, role/store preserved
        old_login = client_recovery.post(
            "/api/v1/auth/login",
            headers=h3,
            json={"identifier": "owner@kiranaiq.in", "password": "OldPassword1"},
        )
        assert old_login.status_code == 401

        new_login = client_recovery.post(
            "/api/v1/auth/login",
            headers=h3,
            json={"identifier": "owner@kiranaiq.in", "password": "NewStrongPass9"},
        )
        assert new_login.status_code == 200
        assert new_login.json()["user"]["role"] == "ADMIN"

        with app.state.session_factory() as db:
            user = db.scalar(select(User).where(User.email == "owner@kiranaiq.in"))
            assert user is not None
            assert verify_password("NewStrongPass9", user.password_hash) is True


def test_otp_attempt_limit_expired_cooldown_and_delivery_failures(tmp_path: Path) -> None:
    mailer = _FakeEmailProvider()
    app = _build_test_app(tmp_path, mailer)

    with TestClient(app) as client:
        headers = _setup_admin(client)

        # Request OTP
        r1 = client.post("/api/v1/auth/forgot-password", headers=headers, json={"email": "owner@kiranaiq.in"})
        assert r1.status_code == 200
        assert len(mailer.sent) == 1
        first_otp = str(mailer.sent[0]["otp_code"])

        # Resend within cooldown does NOT send a second email
        r2 = client.post("/api/v1/auth/forgot-password", headers=headers, json={"email": "owner@kiranaiq.in"})
        assert r2.status_code == 200
        assert len(mailer.sent) == 1

        # 5 wrong OTP attempts lock/consume the OTP
        wrong_otp = "000000" if first_otp != "000000" else "111111"
        for i in range(4):
            bad = client.post(
                "/api/v1/auth/verify-reset-otp",
                headers=headers,
                json={"email": "owner@kiranaiq.in", "otp": wrong_otp},
            )
            assert bad.status_code == 400, f"attempt {i + 1}"
        fifth = client.post(
            "/api/v1/auth/verify-reset-otp",
            headers=headers,
            json={"email": "owner@kiranaiq.in", "otp": wrong_otp},
        )
        assert fifth.status_code == 429

        # Even correct OTP is now rejected because record was consumed
        after_lock = client.post(
            "/api/v1/auth/verify-reset-otp",
            headers=headers,
            json={"email": "owner@kiranaiq.in", "otp": first_otp},
        )
        assert after_lock.status_code == 400

        # Request new OTP and expire it manually
        r3 = client.post("/api/v1/auth/forgot-password", headers=headers, json={"email": "owner@kiranaiq.in"})
        assert r3.status_code == 200
        assert len(mailer.sent) == 2
        second_otp = str(mailer.sent[1]["otp_code"])

        with app.state.session_factory() as db:
            latest = db.scalar(
                select(PasswordResetOtp).order_by(PasswordResetOtp.id.desc()).limit(1)
            )
            assert latest is not None
            latest.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

        expired_res = client.post(
            "/api/v1/auth/verify-reset-otp",
            headers=headers,
            json={"email": "owner@kiranaiq.in", "otp": second_otp},
        )
        assert expired_res.status_code == 400

        # Email delivery failure returns 503 safely
        mailer.fail_mode = "delivery"
        fail_res = client.post(
            "/api/v1/auth/forgot-password",
            headers=headers,
            json={"email": "owner@kiranaiq.in"},
        )
        assert fail_res.status_code == 503

        # Unconfigured SMTP returns 503 without enumerating accounts
        mailer.fail_mode = None
        mailer.configured = False
        unconf_res = client.post(
            "/api/v1/auth/forgot-password",
            headers=headers,
            json={"email": "unknown@kiranaiq.in"},
        )
        assert unconf_res.status_code == 503


def test_smtp_email_provider_starttls_ssl_refused_and_safe_logging(monkeypatch, caplog) -> None:
    import logging
    import smtplib

    from app.services.email_service import EmailDeliveryError, SmtpEmailProvider

    events: list[tuple[str, object]] = []

    class _FakeSmtp:
        def __init__(self, host: str, port: int, timeout: int = 15, context=None) -> None:
            events.append(("init", (host, port, timeout, context is not None)))
            self.refused: dict[str, tuple[int, bytes]] = {}
            self.fail_auth = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self) -> None:
            events.append(("ehlo", None))

        def starttls(self, context=None) -> None:
            events.append(("starttls", context is not None))

        def login(self, user: str, password: str) -> None:
            if self.fail_auth:
                raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed")
            events.append(("login", (user, password)))

        def send_message(self, msg):
            events.append(("send", (msg["From"], msg["To"], msg["Subject"])))
            return self.refused

    monkeypatch.setattr(smtplib, "SMTP", _FakeSmtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _FakeSmtp)

    cfg = Settings(
        app_env="test",
        smtp_host=" smtp.gmail.com ",
        smtp_port=587,
        smtp_username=" sender@gmail.com ",
        smtp_password=" app-pass-secret ",
        smtp_from_email="",
        smtp_use_tls=True,
    )
    provider = SmtpEmailProvider(cfg)
    assert provider.is_configured() is True

    email_logger = logging.getLogger("app.services.email_service")
    email_logger.disabled = False
    logging.getLogger("app").disabled = False
    with caplog.at_level(logging.INFO, logger="app.services.email_service"):
        provider.send_password_reset_otp(
            to_email="owner@kiranaiq.in",
            recipient_name="Om",
            otp_code="654321",
            ttl_minutes=10,
        )

    assert ("starttls", True) in events
    assert ("login", ("sender@gmail.com", "app-pass-secret")) in events
    assert any(k == "send" and v[1] == "owner@kiranaiq.in" for k, v in events)
    assert "654321" not in caplog.text
    assert "app-pass-secret" not in caplog.text
    assert "owner@kiranaiq.in" not in caplog.text
    assert "SMTP stage=send_accepted" in caplog.text

    # Refused recipient raises EmailDeliveryError
    class _RefusingSmtp(_FakeSmtp):
        def send_message(self, msg):
            return {"owner@kiranaiq.in": (550, b"5.1.1 User unknown")}

    monkeypatch.setattr(smtplib, "SMTP_SSL", _RefusingSmtp)
    ssl_cfg = Settings(
        app_env="test",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        smtp_username="sender@gmail.com",
        smtp_password="app-pass-secret",
        smtp_from_email="sender@gmail.com",
        smtp_use_tls=True,
    )
    ssl_provider = SmtpEmailProvider(ssl_cfg)
    try:
        ssl_provider.send_password_reset_otp(
            to_email="owner@kiranaiq.in",
            recipient_name="Om",
            otp_code="654321",
            ttl_minutes=10,
        )
        raise AssertionError("Expected EmailDeliveryError for refused recipient")
    except EmailDeliveryError:
        pass

    # Authentication error raises EmailDeliveryError without exposing password
    class _BadAuthSmtp(_FakeSmtp):
        def login(self, user: str, password: str) -> None:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Bad credentials")

    monkeypatch.setattr(smtplib, "SMTP", _BadAuthSmtp)
    caplog.clear()
    try:
        provider.send_password_reset_otp(
            to_email="owner@kiranaiq.in",
            recipient_name="Om",
            otp_code="654321",
            ttl_minutes=10,
        )
        raise AssertionError("Expected EmailDeliveryError for SMTP auth failure")
    except EmailDeliveryError as exc:
        assert "authentication failed" in str(exc).lower()
    assert "app-pass-secret" not in caplog.text
    assert "654321" not in caplog.text


def test_smtp_env_var_loading_and_gmail_app_password_spaces(monkeypatch) -> None:
    import smtplib

    from app.services.email_service import SmtpEmailProvider

    captured_login: list[tuple[str, str]] = []

    class _GmailSmtp:
        def __init__(self, host: str, port: int, timeout: int = 15, context=None) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self) -> None:
            pass

        def starttls(self, context=None) -> None:
            pass

        def login(self, user: str, password: str) -> None:
            captured_login.append((user, password))

        def send_message(self, msg):
            return {}

    monkeypatch.setattr(smtplib, "SMTP", _GmailSmtp)
    monkeypatch.setenv("SMTP_HOST", ' "smtp.gmail.com" ')
    monkeypatch.setenv("SMTP_PORT", " 587 ")
    monkeypatch.setenv("SMTP_USERNAME", " demo.owner@gmail.com ")
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop")
    monkeypatch.setenv("SMTP_FROM_EMAIL", " demo.owner@gmail.com ")
    monkeypatch.setenv("SMTP_USE_TLS", "true")

    cfg = Settings(_env_file=None)
    provider = SmtpEmailProvider(cfg)
    assert provider.is_configured() is True
    diag = provider.diagnostic_summary()
    assert diag == {
        "configured": True,
        "host_set": True,
        "port": 587,
        "from_set": True,
        "username_set": True,
        "password_set": True,
        "use_tls": True,
    }

    provider.send_password_reset_otp(
        to_email="user@kiranaiq.in",
        recipient_name="Demo",
        otp_code="112233",
        ttl_minutes=10,
    )
    assert captured_login == [("demo.owner@gmail.com", "abcdefghijklmnop")]

    # Empty SMTP_PORT falls back cleanly to 587 and missing host reports unconfigured
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("SMTP_PORT", "")
    missing_cfg = Settings(_env_file=None)
    missing_provider = SmtpEmailProvider(missing_cfg)
    assert missing_provider.is_configured() is False
    assert missing_provider.diagnostic_summary()["port"] == 587


def test_update_profile_email_requires_password_and_updates_store_name(tmp_path: Path) -> None:
    mailer = _FakeEmailProvider()
    app = _build_test_app(tmp_path, mailer)

    with TestClient(app) as client:
        headers = _setup_admin(client)
        login_res = client.post(
            "/api/v1/auth/login",
            headers=headers,
            json={"identifier": "owner@kiranaiq.in", "password": "OldPassword1"},
        )
        assert login_res.status_code == 200
        headers = {"X-CSRF-Token": login_res.json()["csrf_token"]}

        # Changing email without current password fails with 401
        bad_email = client.patch(
            "/api/v1/auth/profile",
            headers=headers,
            json={"email": "newowner@kiranaiq.in"},
        )
        assert bad_email.status_code == 401

        # Changing name, store name, and email with valid current password succeeds
        ok_res = client.patch(
            "/api/v1/auth/profile",
            headers=headers,
            json={
                "owner_name": "Om Kulkarni",
                "store_name": "Shree Kirana Mart",
                "email": "newowner@kiranaiq.in",
                "current_password": "OldPassword1",
            },
        )
        assert ok_res.status_code == 200
        body = ok_res.json()
        assert body["owner_name"] == "Om Kulkarni"
        assert body["store_name"] == "Shree Kirana Mart"
        assert body["email"] == "newowner@kiranaiq.in"
