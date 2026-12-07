"""Integration tests for P3: SaaS Subscriptions, Quotas & Onboarding Intelligence."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.core.security import hash_password
from app.main import create_app
from app.models import SecurityAuditLog, Store, StoreSubscription, User


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color=color).save(buf, format="PNG")
    return buf.getvalue()


def test_p3_quotas_subscriptions_rollover_and_onboarding(
    migrated_db_url: str, tmp_path: Path
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage = tmp_path / "storage"
    storage.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as db:
        sa = User(
            username="p3_superadmin",
            email="p3_sa@example.com",
            owner_name="SA",
            password_hash=hash_password("SuperPass!123"),
            role="SUPER_ADMIN",
            is_active=True,
        )
        store = Store(name="P3 Kirana", owner_name="P3 Owner", is_active=True)
        db.add_all([sa, store])
        db.flush()
        owner = User(
            username="p3_owner",
            email="p3_owner@example.com",
            owner_name="P3 Owner",
            password_hash=hash_password("OwnerPass!123"),
            role="STORE_OWNER",
            is_active=True,
            store_id=store.id,
        )
        db.add(owner)
        db.commit()
        store_id = store.id
    engine.dispose()

    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-for-p3-subscriptions",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage),
        rate_limit_enabled=False,
        notification_sweep_enabled=False,
    )
    app = create_app(custom_settings=settings)
    with TestClient(app) as client:
        # 1. Owner logs in and checks usage (defaults to FREE plan)
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        login_owner = client.post(
            "/api/v1/auth/login",
            json={"identifier": "p3_owner", "password": "OwnerPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert login_owner.status_code == 200
        owner_csrf = login_owner.json()["csrf_token"]

        usage = client.get("/api/v1/dashboard/usage").json()
        assert usage["plan_code"] == "FREE"
        assert usage["monthly_invoice_limit"] == 50
        assert usage["max_staff_users"] == 2
        assert usage["warning_80_pct"] is False

        # Owner cannot access Super Admin subscription endpoints
        assert client.get("/api/v1/super-admin/subscriptions").status_code == 403
        assert client.get("/api/v1/super-admin/onboarding").status_code == 403

        # 2. Super Admin sets custom_invoice_limit=2 and custom_staff_limit=1
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        login_sa = client.post(
            "/api/v1/auth/login",
            json={"identifier": "p3_superadmin", "password": "SuperPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert login_sa.status_code == 200
        sa_csrf = login_sa.json()["csrf_token"]

        upd = client.patch(
            f"/api/v1/super-admin/subscriptions/{store_id}",
            json={"plan_code": "STARTER", "custom_invoice_limit": 2, "custom_staff_limit": 1},
            headers={"X-CSRF-Token": sa_csrf},
        )
        assert upd.status_code == 200
        assert upd.json()["plan_code"] == "STARTER"
        assert upd.json()["monthly_invoice_limit"] == 2

        # 3. Switch back to owner: upload 2 invoices (2nd triggers 80%+ warning, 3rd blocked with 403)
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        login_owner = client.post(
            "/api/v1/auth/login",
            json={"identifier": "p3_owner", "password": "OwnerPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        owner_csrf = login_owner.json()["csrf_token"]

        u1 = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": owner_csrf},
            files={"file": ("b1.png", _png_bytes((10, 20, 30)), "image/png")},
        )
        assert u1.status_code == 201
        u2 = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": owner_csrf},
            files={"file": ("b2.png", _png_bytes((40, 50, 60)), "image/png")},
        )
        assert u2.status_code == 201
        usage_full = client.get("/api/v1/dashboard/usage").json()
        assert usage_full["warning_80_pct"] is True

        u3 = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": owner_csrf},
            files={"file": ("b3.png", _png_bytes((70, 80, 90)), "image/png")},
        )
        assert u3.status_code == 403
        assert "limit reached" in u3.json()["detail"].lower()

        # Staff quota: 1 allowed, 2nd blocked
        s1 = client.post(
            "/api/v1/auth/staff",
            headers={"X-CSRF-Token": owner_csrf},
            json={
                "full_name": "Staff One",
                "username": "p3_staff1",
                "email": "s1@example.com",
                "password": "StaffPassword!123",
                "confirm_password": "StaffPassword!123",
            },
        )
        assert s1.status_code == 201
        s2 = client.post(
            "/api/v1/auth/staff",
            headers={"X-CSRF-Token": owner_csrf},
            json={
                "full_name": "Staff Two",
                "username": "p3_staff2",
                "email": "s2@example.com",
                "password": "StaffPassword!123",
                "confirm_password": "StaffPassword!123",
            },
        )
        assert s2.status_code == 403

        # 4. Simulate safe monthly rollover (old period_start_ym) -> usage resets without deleting invoices
        eng_chk = build_engine(migrated_db_url)
        with build_session_factory(eng_chk)() as db:
            sub = db.scalar(select(StoreSubscription).where(StoreSubscription.store_id == store_id))
            assert sub is not None
            sub.period_start_ym = "2020-01"
            db.commit()
        eng_chk.dispose()

        usage_reset = client.get("/api/v1/dashboard/usage").json()
        assert usage_reset["invoices_used"] == 0

        # 5. Super Admin Onboarding Intelligence & Audit Log check
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "p3_superadmin", "password": "SuperPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        ob = client.get("/api/v1/super-admin/onboarding")
        assert ob.status_code == 200
        ob_item = ob.json()["items"][0]
        assert ob_item["store_id"] == store_id
        assert ob_item["health_score"] >= 40  # active (+20) + first upload (+20)
        assert ob_item["invoice_count"] == 2

    eng_audit = build_engine(migrated_db_url)
    with build_session_factory(eng_audit)() as db:
        assert (
            db.scalar(
                select(SecurityAuditLog).where(
                    SecurityAuditLog.event_type == "super_admin_subscription_updated"
                )
            )
            is not None
        )
    eng_audit.dispose()
