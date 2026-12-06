"""Integration tests for the 5-module Super Admin Command Center."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.core.metrics import runtime_metrics
from app.core.security import hash_password, login_lockout
from app.main import create_app
from app.models import Store, User


def _build_client(migrated_db_url: str, tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-for-super-admin-command-center-tests",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage"),
        rate_limit_enabled=False,
        notification_sweep_enabled=False,
    )
    app = create_app(custom_settings=settings)
    return TestClient(app), settings


def _login(client: TestClient, username: str, password: str) -> str:
    csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": username, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert res.status_code == 200, res.text
    return res.json()["csrf_token"]


def _seed_super_admin_and_shops(migrated_db_url: str) -> tuple[int, int, int]:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    with SessionLocal() as db:
        sa = User(
            username="cmd_superadmin",
            email="cmd_sa@example.com",
            owner_name="Platform Owner",
            password_hash=hash_password("SuperPass!123"),
            role="SUPER_ADMIN",
            is_active=True,
            store_id=None,
        )
        store_a = Store(name="Alpha Kirana", owner_name="Alpha Owner", is_active=True)
        db.add_all([sa, store_a])
        db.flush()

        owner_a = User(
            username="alpha_owner",
            email="alpha@example.com",
            owner_name="Alpha Owner",
            password_hash=hash_password("OwnerPass!123"),
            role="STORE_OWNER",
            is_active=True,
            store_id=store_a.id,
        )
        staff_a = User(
            username="alpha_staff",
            email="staff@example.com",
            owner_name="Alpha Staff",
            password_hash=hash_password("StaffPass!123"),
            role="STAFF",
            is_active=True,
            store_id=store_a.id,
        )
        db.add_all([owner_a, staff_a])
        db.commit()
        ids = (sa.id, owner_a.id, staff_a.id)
    engine.dispose()
    return ids


def test_command_center_rbac_blocks_owners_staff_and_unauth(
    migrated_db_url: str, tmp_path: Path
) -> None:
    _, owner_id, staff_id = _seed_super_admin_and_shops(migrated_db_url)
    client, _ = _build_client(migrated_db_url, tmp_path)

    protected_gets = [
        "/api/v1/super-admin/analytics",
        "/api/v1/super-admin/business-intelligence",
        "/api/v1/super-admin/observability",
        "/api/v1/super-admin/security-forensics",
        f"/api/v1/super-admin/accounts/{owner_id}/security-history",
        "/api/v1/super-admin/governance/config",
    ]
    with client:
        for path in protected_gets:
            assert client.get(path).status_code == 401

        # Shop owner blocked
        _login(client, "alpha_owner", "OwnerPass!123")
        for path in protected_gets:
            assert client.get(path).status_code == 403

        # Staff blocked
        staff_csrf = _login(client, "alpha_staff", "StaffPass!123")
        for path in protected_gets:
            assert client.get(path).status_code == 403

        # Public registration cannot create SUPER_ADMIN
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "store_name": "Beta Store",
                "owner_name": "Beta Owner",
                "username": "beta_owner",
                "email": "beta@example.com",
                "password": "BetaPassword!123",
                "confirm_password": "BetaPassword!123",
                "role": "SUPER_ADMIN",
            },
            headers={"X-CSRF-Token": staff_csrf},
        )
        assert reg.status_code == 201
        assert reg.json()["role"] == "STORE_OWNER"
        assert staff_id > 0


def test_analytics_business_intel_and_observability_endpoints(
    migrated_db_url: str, tmp_path: Path
) -> None:
    _seed_super_admin_and_shops(migrated_db_url)
    client, _ = _build_client(migrated_db_url, tmp_path)

    with client:
        _login(client, "cmd_superadmin", "SuperPass!123")

        # Empty-invoice / 7d / 30d / custom range analytics
        a7 = client.get("/api/v1/super-admin/analytics?range=7d")
        assert a7.status_code == 200
        d7 = a7.json()
        assert d7["total_shops"] == 1
        assert d7["active_shops"] == 1
        assert d7["total_shop_owners"] == 1
        assert d7["total_staff"] == 1
        assert len(d7["daily_trends"]) == 7

        today = date.today()
        a_custom = client.get(
            f"/api/v1/super-admin/analytics?range=custom&start_date={(today - timedelta(days=2)).isoformat()}&end_date={today.isoformat()}"
        )
        assert a_custom.status_code == 200
        assert len(a_custom.json()["daily_trends"]) == 3

        # Business intelligence (anonymized + disclaimers)
        bi = client.get("/api/v1/super-admin/business-intelligence")
        assert bi.status_code == 200
        bi_data = bi.json()
        assert "anonymized" in bi_data["privacy_note"].lower()
        assert "historical" in bi_data["price_disclaimer"].lower()
        assert len(bi_data["recommendations"]) >= 1

        # Observability & threshold alert trigger
        runtime_metrics.record_ai_call(duration_ms=120.0, success=False, error_summary="Gemini upstream temporary error (503).")
        runtime_metrics.record_ai_call(duration_ms=130.0, success=False, error_summary="Gemini upstream temporary error (503).")
        runtime_metrics.record_ai_call(duration_ms=140.0, success=False, error_summary="Gemini upstream temporary error (503).")
        obs = client.get("/api/v1/super-admin/observability")
        assert obs.status_code == 200
        obs_data = obs.json()
        assert obs_data["database_connected"] is True
        assert obs_data["ai_error_categories"].get("UPSTREAM_5XX", 0) >= 3
        assert any(a["id"] == "gemini-failures" for a in obs_data["alerts"])


def test_security_forensics_unlock_force_logout_and_governance(
    migrated_db_url: str, tmp_path: Path
) -> None:
    sa_id, owner_id, _ = _seed_super_admin_and_shops(migrated_db_url)
    client_sa, _ = _build_client(migrated_db_url, tmp_path)
    client_owner, _ = _build_client(migrated_db_url, tmp_path)

    login_lockout.reset()
    for _ in range(5):
        login_lockout.record_failure("alpha_owner")

    with client_owner:
        _login(client_owner, "alpha_owner", "OwnerPass!123") if False else None

    with client_sa:
        csrf_sa = _login(client_sa, "cmd_superadmin", "SuperPass!123")

        # Forensics lists active lockout
        for_res = client_sa.get("/api/v1/super-admin/security-forensics")
        assert for_res.status_code == 200
        f_data = for_res.json()
        assert any(x["identifier"] == "alpha_owner" for x in f_data["active_lockouts"])

        # Unlock account
        unl = client_sa.post(
            f"/api/v1/super-admin/accounts/{owner_id}/unlock",
            headers={"X-CSRF-Token": csrf_sa},
        )
        assert unl.status_code == 200
        assert unl.json()["lockout_cleared"] is True

        # Owner can now log in
        with client_owner:
            _login(client_owner, "alpha_owner", "OwnerPass!123")
            assert client_owner.get("/api/v1/auth/status").json()["authenticated"] is True

            # Super Admin force-logouts owner -> owner session invalidated
            fl = client_sa.post(
                f"/api/v1/super-admin/accounts/{owner_id}/force-logout",
                headers={"X-CSRF-Token": csrf_sa},
            )
            assert fl.status_code == 200
            assert fl.json()["session_version"] == 2
            assert client_owner.get("/api/v1/auth/status").json()["authenticated"] is False

        # Cannot force-logout own active Super Admin session
        self_fl = client_sa.post(
            f"/api/v1/super-admin/accounts/{sa_id}/force-logout",
            headers={"X-CSRF-Token": csrf_sa},
        )
        assert self_fl.status_code == 400

        # Account security history contains no password hashes
        hist = client_sa.get(f"/api/v1/super-admin/accounts/{owner_id}/security-history")
        assert hist.status_code == 200
        assert "password_hash" not in hist.text

        # Governance config: disable self-registration & enable maintenance mode
        patch_res = client_sa.patch(
            "/api/v1/super-admin/governance/config",
            json={
                "allow_self_registration": False,
                "maintenance_mode": True,
                "maintenance_message": "Planned upgrade window",
            },
            headers={"X-CSRF-Token": csrf_sa},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["maintenance_mode"] is True

        # Tenant route returns 503 during maintenance, Super Admin & health still work
        assert client_sa.get("/api/v1/invoices").status_code == 503
        assert client_sa.get("/health").status_code == 200
        assert client_sa.get("/api/v1/super-admin/overview").status_code == 200

        # Disable maintenance mode and restore registration
        client_sa.patch(
            "/api/v1/super-admin/governance/config",
            json={"maintenance_mode": False, "allow_self_registration": True},
            headers={"X-CSRF-Token": csrf_sa},
        )
