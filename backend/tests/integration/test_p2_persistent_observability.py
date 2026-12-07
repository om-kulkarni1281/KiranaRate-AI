"""Integration tests for P2: Persistent Observability & Backup Intelligence."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.core.metrics import RuntimeMetrics
from app.core.security import hash_password
from app.main import create_app
from app.models import SecurityAuditLog, Store, User
from app.services.observability_persistence import flush_runtime_metrics_to_db


def test_p2_persistent_observability_and_manual_backup(
    migrated_db_url: str, tmp_path: Path
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)
    storage = tmp_path / "storage"
    storage.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as db:
        sa = User(
            username="p2_superadmin",
            email="p2_sa@example.com",
            owner_name="SA",
            password_hash=hash_password("SuperPass!123"),
            role="SUPER_ADMIN",
            is_active=True,
        )
        store = Store(name="P2 Shop", owner_name="P2 Owner", is_active=True)
        db.add_all([sa, store])
        db.flush()
        owner = User(
            username="p2_owner",
            email="p2_owner@example.com",
            owner_name="P2 Owner",
            password_hash=hash_password("OwnerPass!123"),
            role="STORE_OWNER",
            is_active=True,
            store_id=store.id,
        )
        db.add(owner)
        db.commit()

        # Simulate metrics recorded before a container restart
        metrics = RuntimeMetrics()
        metrics.record_http_request(18.0, 200, method="GET", path="/api/v1/invoices")
        metrics.record_http_request(42.0, 404, method="GET", path="/api/v1/invoices/99")
        metrics.record_ai_call(duration_ms=250.0, success=True)
        metrics.record_ai_call(
            duration_ms=310.0,
            success=False,
            error_summary="Gemini upstream temporary error (503).",
        )
        metrics.record_telegram_poll()
        metrics.record_notification_sweep(duration_ms=12.0)

        flushed = flush_runtime_metrics_to_db(db, metrics=metrics)
        assert flushed is True

    engine.dispose()

    # Start a fresh app (simulating restart) and verify history + backup endpoints
    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-for-p2-observability",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage),
        rate_limit_enabled=False,
        notification_sweep_enabled=False,
    )
    app = create_app(custom_settings=settings)
    with TestClient(app) as client:
        # Owner blocked
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        client.post(
            "/api/v1/auth/login",
            json={"identifier": "p2_owner", "password": "OwnerPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert client.get("/api/v1/super-admin/observability/history").status_code == 403
        assert client.get("/api/v1/super-admin/backups/status").status_code == 403

        # Super Admin login
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "p2_superadmin", "password": "SuperPass!123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert login.status_code == 200
        sa_csrf = login.json()["csrf_token"]

        hist = client.get("/api/v1/super-admin/observability/history?range=24h")
        assert hist.status_code == 200
        h_data = hist.json()
        assert h_data["has_persisted_data"] is True
        assert len(h_data["points"]) >= 1
        assert h_data["points"][0]["api_requests"] == 2
        assert h_data["points"][0]["api_4xx"] == 1
        assert h_data["points"][0]["ai_failed"] == 1
        assert h_data["error_categories_total"].get("UPSTREAM_5XX") == 1

        # Backup status before manual backup
        b_status = client.get("/api/v1/super-admin/backups/status")
        assert b_status.status_code == 200
        assert b_status.json()["integrity_status"] == "UNAVAILABLE"

        # Trigger manual backup
        b_run = client.post(
            "/api/v1/super-admin/backups/run",
            headers={"X-CSRF-Token": sa_csrf},
        )
        assert b_run.status_code == 200, b_run.text
        b_data = b_run.json()
        assert b_data["integrity_status"] == "VERIFIED"
        assert b_data["offsite_status"] == "VERIFIED"
        assert b_data["backup_files_count"] >= 1
        assert b_data["latest_backup_sha256"] is not None

    engine2 = build_engine(migrated_db_url)
    with build_session_factory(engine2)() as db:
        audit = db.scalar(
            select(SecurityAuditLog).where(
                SecurityAuditLog.event_type == "super_admin_manual_backup"
            )
        )
        assert audit is not None
    engine2.dispose()
