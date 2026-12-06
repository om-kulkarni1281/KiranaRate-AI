"""Integration tests for Super Admin Portal, RBAC, tenant isolation, and audit logging."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import build_engine, build_session_factory
from app.core.security import hash_password
from app.models import User


def _csrf(client: TestClient) -> str:
    return client.get("/api/v1/auth/status").json()["csrf_token"]


def _register_store(client: TestClient, *, name: str, owner: str, username: str, email: str) -> None:
    csrf = _csrf(client)
    res = client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={
            "store_name": name,
            "owner_name": owner,
            "email": email,
            "username": username,
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["role"] == "STORE_OWNER"


def test_super_admin_rbac_isolation_shop_control_and_audit(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    # 1. Unauthenticated access to Super Admin APIs -> 401
    assert client.get("/api/v1/super-admin/overview").status_code == 401
    assert client.get("/api/v1/super-admin/shops").status_code == 401
    assert client.get("/api/v1/super-admin/accounts").status_code == 401
    assert client.get("/api/v1/super-admin/monitoring").status_code == 401
    assert client.get("/api/v1/super-admin/audit-logs").status_code == 401

    # 2. Register two independent stores (public registration never grants SUPER_ADMIN)
    _register_store(
        client,
        name="Alpha Kirana",
        owner="Alpha Owner",
        username="alpha_owner",
        email="alpha@store.in",
    )
    _register_store(
        client,
        name="Beta Kirana",
        owner="Beta Owner",
        username="beta_owner",
        email="beta@store.in",
    )

    # 3. Login as Alpha Store Owner -> blocked (403) from all Super Admin endpoints
    csrf = _csrf(client)
    li_alpha = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "alpha_owner", "password": "Password123"},
    )
    assert li_alpha.status_code == 200
    csrf_alpha = li_alpha.json()["csrf_token"]

    assert client.get("/api/v1/super-admin/overview").status_code == 403
    assert client.get("/api/v1/super-admin/shops").status_code == 403
    assert client.get("/api/v1/super-admin/accounts").status_code == 403
    assert client.get("/api/v1/super-admin/monitoring").status_code == 403
    assert client.get("/api/v1/super-admin/audit-logs").status_code == 403

    # Create a Staff user under Alpha Kirana & verify Staff is also blocked (403)
    staff_res = client.post(
        "/api/v1/auth/staff",
        headers={"X-CSRF-Token": csrf_alpha},
        json={
            "full_name": "Alpha Staff",
            "username": "alpha_staff",
            "email": "staff@alpha.in",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert staff_res.status_code == 201
    staff_id = staff_res.json()["id"]

    lo = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_alpha})
    csrf_s = lo.json()["csrf_token"]
    li_staff = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_s},
        json={"identifier": "alpha_staff", "password": "Password123"},
    )
    assert li_staff.status_code == 200
    assert client.get("/api/v1/super-admin/overview").status_code == 403
    csrf_s = li_staff.json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_s})

    # 4. Provision SUPER_ADMIN directly in DB (simulating provision_super_admin.py CLI)
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    with SessionLocal() as db:
        sa = User(
            store_id=None,
            owner_name="Platform Owner",
            username="platform_super",
            email="super@kiranaiq.in",
            password_hash=hash_password("SuperPass123!"),
            role="SUPER_ADMIN",
            is_active=True,
        )
        db.add(sa)
        db.commit()
        sa_id = sa.id
    engine.dispose()

    csrf_sa = _csrf(client)
    li_sa = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_sa},
        json={"identifier": "platform_super", "password": "SuperPass123!"},
    )
    assert li_sa.status_code == 200
    assert li_sa.json()["user"]["role"] == "SUPER_ADMIN"
    csrf_sa = li_sa.json()["csrf_token"]

    # 5. Overview matches DB counts
    ov = client.get("/api/v1/super-admin/overview").json()
    assert ov["total_shops"] == 2
    assert ov["active_shops"] == 2
    assert ov["inactive_shops"] == 0
    assert ov["total_shop_owners"] == 2
    assert ov["total_staff"] == 1

    # 6. Shops list, search, and detail (no password_hash or secrets exposed)
    shops = client.get("/api/v1/super-admin/shops?search=Alpha").json()
    assert shops["total"] == 1
    alpha_shop = shops["items"][0]
    assert alpha_shop["name"] == "Alpha Kirana"
    assert "password_hash" not in alpha_shop

    detail = client.get(f"/api/v1/super-admin/shops/{alpha_shop['id']}").json()
    assert detail["staff_count"] == 1
    assert detail["owner_username"] == "alpha_owner"

    # 7. Deactivate Alpha Kirana -> blocks Alpha login while Beta remains active
    deact = client.patch(
        f"/api/v1/super-admin/shops/{alpha_shop['id']}/status",
        headers={"X-CSRF-Token": csrf_sa},
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Self-suspension blocked (400)
    self_susp = client.patch(
        f"/api/v1/super-admin/accounts/{sa_id}/status",
        headers={"X-CSRF-Token": csrf_sa},
        json={"is_active": False},
    )
    assert self_susp.status_code == 400

    # Suspend Alpha Staff account
    susp_staff = client.patch(
        f"/api/v1/super-admin/accounts/{staff_id}/status",
        headers={"X-CSRF-Token": csrf_sa},
        json={"is_active": False},
    )
    assert susp_staff.status_code == 200
    assert susp_staff.json()["is_active"] is False

    # Monitoring & Audit Logs work and record admin actions
    mon = client.get("/api/v1/super-admin/monitoring").json()
    assert mon["database_connected"] is True
    assert mon["backend_status"] == "ok"

    logs = client.get("/api/v1/super-admin/audit-logs?event_type=super_admin_shop_status_updated").json()
    assert logs["total"] == 1
    assert logs["items"][0]["actor_username"] == "platform_super"

    # Logout Super Admin and verify Alpha Owner is blocked (403) while Beta Owner still logs in (200)
    lo_sa = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_sa})
    csrf_test = lo_sa.json()["csrf_token"]
    blocked_alpha = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_test},
        json={"identifier": "alpha_owner", "password": "Password123"},
    )
    assert blocked_alpha.status_code == 403

    ok_beta = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf_test},
        json={"identifier": "beta_owner", "password": "Password123"},
    )
    assert ok_beta.status_code == 200


def test_provision_super_admin_validation_and_creation(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    from scripts.provision_super_admin import provision_super_admin

    # Invalid username, email, and weak password are rejected cleanly (never AttributeError)
    ok_u, msg_u = provision_super_admin(
        username="x",
        email="admin@kiranaiq.in",
        password="StrongPassword123!",
        database_url=migrated_db_url,
    )
    assert ok_u is False
    assert "Username" in msg_u

    ok_e, msg_e = provision_super_admin(
        username="platform_cli_admin",
        email="not-an-email",
        password="StrongPassword123!",
        database_url=migrated_db_url,
    )
    assert ok_e is False
    assert "email" in msg_e.lower()

    ok_p, msg_p = provision_super_admin(
        username="platform_cli_admin",
        email="admin@kiranaiq.in",
        password="weak",
        database_url=migrated_db_url,
    )
    assert ok_p is False
    assert "Password" in msg_p

    # Valid provisioning succeeds and can log in via /api/v1/auth/login
    ok, msg = provision_super_admin(
        username="Platform_CLI_Admin",
        email="Admin@KiranaIQ.in",
        password="StrongPassword123!",
        name="Platform CLI Owner",
        database_url=migrated_db_url,
    )
    assert ok is True
    assert "platform_cli_admin" in msg

    # Duplicate provisioning is rejected cleanly
    ok_dup, msg_dup = provision_super_admin(
        username="platform_cli_admin",
        email="other@kiranaiq.in",
        password="StrongPassword123!",
        database_url=migrated_db_url,
    )
    assert ok_dup is False
    assert "already exists" in msg_dup

    csrf = _csrf(client)
    li = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "platform_cli_admin", "password": "StrongPassword123!"},
    )
    assert li.status_code == 200
    assert li.json()["user"]["role"] == "SUPER_ADMIN"


def test_promote_existing_store_owner_preserves_password_and_store_data(
    client: TestClient,
    migrated_db_url: str,
) -> None:
    from scripts.provision_super_admin import promote_existing_to_super_admin

    _register_store(
        client,
        name="Om Kirana Test",
        owner="Om Kulkarni",
        username="om_promote",
        email="om_promote@store.in",
    )

    ok, msg = promote_existing_to_super_admin(
        username="om_promote",
        email="om_promote@store.in",
        database_url=migrated_db_url,
    )
    assert ok is True
    assert "SUPER_ADMIN" in msg

    # Existing password works & user accesses /api/v1/super-admin/overview
    csrf = _csrf(client)
    li = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"identifier": "om_promote", "password": "Password123"},
    )
    assert li.status_code == 200
    assert li.json()["user"]["role"] == "SUPER_ADMIN"
    assert li.json()["user"]["store_id"] is not None

    ov = client.get("/api/v1/super-admin/overview")
    assert ov.status_code == 200
    assert ov.json()["total_shops"] == 1
