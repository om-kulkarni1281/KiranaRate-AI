"""Integration tests for Alembic schema, health endpoint, and authentication."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.core.config import Settings
from app.core.database import build_engine
from app.main import create_app


def _get_csrf(client: TestClient) -> str:
    res = client.get("/api/v1/auth/status")
    assert res.status_code == 200
    return res.json()["csrf_token"]


def test_alembic_migration_creates_all_core_tables(migrated_db_url: str) -> None:
    engine = build_engine(migrated_db_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    expected = {
        "users",
        "suppliers",
        "products",
        "invoices",
        "invoice_lines",
        "purchases",
        "price_alerts",
        "notification_logs",
        "alembic_version",
    }
    assert expected.issubset(tables)


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["ai_provider"] == "mock"
    assert body["notification_provider"] == "mock"


def test_first_time_setup_login_and_logout_flow(client: TestClient) -> None:
    status_res = client.get("/api/v1/auth/status")
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["needs_setup"] is True
    assert status_data["authenticated"] is False
    csrf = status_data["csrf_token"]

    # Unauthenticated /me rejected
    assert client.get("/api/v1/auth/me").status_code == 401

    # Setup without CSRF rejected
    no_csrf = client.post(
        "/api/v1/auth/setup",
        json={
            "username": "store_owner",
            "email": "owner@store.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert no_csrf.status_code == 403

    # Mismatched password rejected
    mismatch = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "store_owner",
            "email": "owner@store.in",
            "password": "Password123",
            "confirm_password": "Password999",
        },
    )
    assert mismatch.status_code == 422

    # Valid setup succeeds
    created = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "store_owner",
            "email": "owner@store.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert created.status_code == 201
    assert created.json()["username"] == "store_owner"
    assert created.json()["role"] == "ADMIN"

    # Second setup permanently blocked
    csrf = _get_csrf(client)
    duplicate = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "hacker",
            "email": "hacker@store.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert duplicate.status_code == 403

    # Login with invalid password returns 401
    bad_login = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "store_owner", "password": "WrongPassword1"},
    )
    assert bad_login.status_code == 401

    # Login with email succeeds and sets session
    good_login = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "owner@store.in", "password": "Password123"},
    )
    assert good_login.status_code == 200
    login_data = good_login.json()
    assert login_data["authenticated"] is True
    assert login_data["needs_setup"] is False
    assert login_data["user"]["username"] == "store_owner"
    new_csrf = login_data["csrf_token"]

    # Authenticated /me returns user
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "owner@store.in"

    # Logout clears session
    out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert out.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_rate_limiting_enforced_when_enabled(migrated_db_url: str, tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        secret_key="rate-limit-test-secret-key-at-least-32-chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        rate_limit_enabled=True,
        rate_limit_auth_per_minute=2,
    )
    app = create_app(settings)
    with TestClient(app) as rl_client:
        csrf = _get_csrf(rl_client)
        for _ in range(2):
            res = rl_client.post(
                "/api/v1/auth/login",
                headers={"X-CSRF-Token": csrf},
                json={"identifier": "missing", "password": "Password123"},
            )
            assert res.status_code == 401

        blocked = rl_client.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf},
            json={"identifier": "missing", "password": "Password123"},
        )
        assert blocked.status_code == 429


def test_system_metrics_requires_auth_and_tracks_response_time(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert "X-Response-Time-Ms" in health.headers
    assert float(health.headers["X-Response-Time-Ms"]) >= 0.0

    # Must reject unauthenticated callers
    assert client.get("/api/v1/system/metrics").status_code == 401

    csrf = _get_csrf(client)
    setup = client.post(
        "/api/v1/auth/setup",
        headers={"X-CSRF-Token": csrf},
        json={
            "username": "metricsadmin",
            "email": "metrics@kiranaiq.in",
            "password": "StrongPassword123",
            "confirm_password": "StrongPassword123",
        },
    )
    assert setup.status_code == 201

    csrf = _get_csrf(client)
    login = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "metricsadmin", "password": "StrongPassword123"},
    )
    assert login.status_code == 200

    metrics = client.get("/api/v1/system/metrics")
    assert metrics.status_code == 200
    body = metrics.json()
    assert body["database"]["connected"] is True
    assert body["api"]["total_requests"] >= 1
    assert {"api", "ai", "worker", "database", "storage", "queues"}.issubset(body.keys())


def test_change_password_and_session_revocation(migrated_db_url: str, tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        secret_key="session-revocation-test-secret-key-32chars",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as client_a, TestClient(app) as client_b:
        csrf_a = _get_csrf(client_a)
        su = client_a.post(
            "/api/v1/auth/setup",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "username": "revadmin",
                "email": "rev@kiranaiq.in",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        )
        assert su.status_code == 201

        # Log in on two separate clients (Session A and Session B)
        for c in (client_a, client_b):
            csrf = _get_csrf(c)
            li = c.post(
                "/api/v1/auth/login",
                headers={"X-CSRF-Token": csrf},
                json={"identifier": "revadmin", "password": "StrongPassword123"},
            )
            assert li.status_code == 200

        assert client_b.get("/api/v1/auth/me").status_code == 200

        # Wrong current password rejected
        csrf_a = _get_csrf(client_a)
        bad = client_a.post(
            "/api/v1/auth/change-password",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "current_password": "WrongPassword123",
                "new_password": "NewStrongPassword456",
                "confirm_new_password": "NewStrongPassword456",
            },
        )
        assert bad.status_code == 401

        # Valid password change keeps Session A active and revokes Session B
        ok = client_a.post(
            "/api/v1/auth/change-password",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "current_password": "StrongPassword123",
                "new_password": "NewStrongPassword456",
                "confirm_new_password": "NewStrongPassword456",
            },
        )
        assert ok.status_code == 200
        assert client_a.get("/api/v1/auth/me").status_code == 200
        assert client_b.get("/api/v1/auth/me").status_code == 401

        # logout-all revokes Session A too
        csrf_a = ok.json()["csrf_token"]
        lo = client_a.post("/api/v1/auth/logout-all", headers={"X-CSRF-Token": csrf_a})
        assert lo.status_code == 200
        assert client_a.get("/api/v1/auth/me").status_code == 401

        # Re-login with new password and inspect security audit logs
        csrf_a = _get_csrf(client_a)
        li_new = client_a.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": csrf_a},
            json={"identifier": "revadmin", "password": "NewStrongPassword456"},
        )
        assert li_new.status_code == 200
        logs_res = client_a.get("/api/v1/system/audit-logs")
        assert logs_res.status_code == 200
        event_types = [item["event_type"] for item in logs_res.json()["items"]]
        assert "login_success" in event_types
        assert "password_changed" in event_types
        assert "logout_all_sessions" in event_types
