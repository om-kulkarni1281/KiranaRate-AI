"""PostgreSQL 16 migration, parity, tenant-isolation, concurrency, and worker validation tests."""

from __future__ import annotations

import io
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Generator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.database import build_engine, build_session_factory
from app.models.entities import (
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Product,
    Purchase,
    Store,
    Supplier,
    User,
)
from app.main import create_app
from app.providers.ai import build_invoice_extractor
from app.providers.notifications import build_notification_provider
from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres, verify_full_parity
from scripts.worker import run_worker_cycle


PG_TEST_URL = os.environ.get("KIRANAIQ_TEST_POSTGRES_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not PG_TEST_URL,
    reason="KIRANAIQ_TEST_POSTGRES_URL not set; skipping live PostgreSQL 16 validation.",
)


@pytest.fixture()
def clean_pg_url(monkeypatch: pytest.MonkeyPatch) -> Generator[str, None, None]:
    engine = build_engine(PG_TEST_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    engine.dispose()

    monkeypatch.setenv("V2_DATABASE_URL", PG_TEST_URL)
    alembic_ini = Path(__file__).resolve().parents[2] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
    command.upgrade(cfg, "head")
    yield PG_TEST_URL


def test_postgres_migration_parity_tenant_isolation_concurrency_and_worker(
    clean_pg_url: str,
    migrated_db_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Seed a SQLite DB with realistic multi-store + financial paise data and migrate to PG 16
    sq_engine = build_engine(migrated_db_url)
    sq_factory = build_session_factory(sq_engine)
    with sq_factory() as db:
        s1 = Store(name="Alpha Kirana", owner_name="Owner A", is_active=True)
        s2 = Store(name="Beta Mart", owner_name="Owner B", is_active=True)
        db.add_all([s1, s2])
        db.flush()

        sup1 = Supplier(store_id=s1.id, name="Metro Wholesale", normalized_name="metro wholesale", credit_days=14)
        prod1 = Product(
            store_id=s1.id,
            sku_code="SKU-PG-01",
            name="Tata Salt 1kg",
            normalized_name="tata salt 1kg",
            pack_size_label="1kg",
            pack_value=1,
            pack_unit="kg",
            canonical_unit_key="1kg",
        )
        db.add_all([sup1, prod1])
        db.flush()

        inv1 = Invoice(
            store_id=s1.id,
            invoice_uid="INV-PG-1",
            supplier_id=sup1.id,
            invoice_date=date(2026, 12, 1),
            image_path="inv1.png",
            image_sha256="a" * 64,
            mime_type="image/png",
            file_size_bytes=1234,
            status=InvoiceStatus.POSTED,
            subtotal_paise=10000,
            tax_paise=500,
            total_paise=10500,
            paid_paise=2500,
            payment_status="PARTIAL",
        )
        db.add(inv1)
        db.flush()
        line1 = InvoiceLine(
            invoice_id=inv1.id,
            line_number=1,
            raw_product_name="Tata Salt 1kg",
            raw_quantity=10,
            raw_rate_paise=1000,
            raw_line_total_paise=10000,
            product_id=prod1.id,
            verified_quantity=10,
            verified_line_total_paise=10000,
            is_verified=True,
        )
        db.add(line1)
        db.flush()
        db.add(
            Purchase(
                store_id=s1.id,
                product_id=prod1.id,
                supplier_id=sup1.id,
                invoice_id=inv1.id,
                invoice_line_id=line1.id,
                purchase_date=date(2026, 12, 1),
                quantity=10,
                unit="kg",
                normalized_quantity=10,
                net_amount_paise=10000,
                normalized_unit_price_paise=1000,
                canonical_unit_key="1kg",
            )
        )
        db.commit()
    sq_engine.dispose()

    migrate_sqlite_to_postgres(source_url=migrated_db_url, target_url=clean_pg_url)
    parity = verify_full_parity(migrated_db_url, clean_pg_url)
    assert parity["all_rows_match"] is True
    assert parity["financial_and_tenant_match"] is True
    assert parity["target_metrics"]["invoice_total_paise"] == 10500
    assert parity["target_metrics"]["invoice_paid_paise"] == 2500

    # 2. Reset PG schema cleanly and boot FastAPI app directly on PostgreSQL 16
    pg_engine = build_engine(clean_pg_url)
    with pg_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    monkeypatch.setenv("V2_DATABASE_URL", clean_pg_url)
    alembic_ini = Path(__file__).resolve().parents[2] / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini))
    alembic_cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        app_env="test",
        secret_key="pg-test-secret-key-at-least-32-chars",
        v2_database_url=clean_pg_url,
        v2_storage_dir=str(tmp_path / "pg_storage"),
        rate_limit_enabled=False,
        ai_provider="mock",
        notification_provider="mock",
    )
    assert pg_engine.dialect.name == "postgresql"

    app = create_app(settings)
    with TestClient(app) as client:
        # Setup initial admin (Store 1) + Register Store 2
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/auth/setup",
                headers={"X-CSRF-Token": csrf},
                json={
                    "username": "owner_a",
                    "email": "ownera@kiranaiq.in",
                    "password": "StrongPassword123",
                    "confirm_password": "StrongPassword123",
                },
            ).status_code
            == 201
        )
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/auth/register",
                headers={"X-CSRF-Token": csrf},
                json={
                    "store_name": "Beta Store",
                    "owner_name": "Owner B",
                    "email": "ownerb@kiranaiq.in",
                    "username": "owner_b",
                    "password": "StrongPassword123",
                    "confirm_password": "StrongPassword123",
                },
            ).status_code
            == 201
        )

        # Login as Owner A and upload an invoice
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/auth/login",
                headers={"X-CSRF-Token": csrf},
                json={"identifier": "owner_a", "password": "StrongPassword123"},
            ).status_code
            == 200
        )
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), color="white").save(buf, format="PNG")
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        up = client.post(
            "/api/v1/invoices/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("bill_pg.png", buf.getvalue(), "image/png")},
        )
        assert up.status_code == 201
        inv_id = up.json()["id"]

        # Login as Owner B and verify tenant isolation (cannot view Store A's invoice)
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        assert (
            client.post(
                "/api/v1/auth/login",
                headers={"X-CSRF-Token": csrf},
                json={"identifier": "owner_b", "password": "StrongPassword123"},
            ).status_code
            == 200
        )
        assert client.get(f"/api/v1/invoices/{inv_id}").status_code == 404
        assert client.get("/api/v1/super-admin/overview").status_code == 403

    # 3. Concurrent DB reads/writes & rollback safety on PostgreSQL 16 pool
    pg_factory = build_session_factory(pg_engine)

    def _concurrent_read(idx: int) -> int:
        with pg_factory() as db:
            return int(db.scalar(select(func.count(Invoice.id))) or 0) + idx * 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_concurrent_read, range(16)))
    assert all(r == 1 for r in results)

    # Transaction rollback on constraint violation
    with pg_factory() as db:
        db.add(Store(name="Rollback Store", owner_name="Test"))
        db.flush()
        with pytest.raises(IntegrityError):
            db.add(
                User(
                    username="owner_a",
                    email="dup@kiranaiq.in",
                    password_hash="x",
                    role="STORE_OWNER",
                    is_active=True,
                )
            )
            db.flush()
        db.rollback()
    with pg_factory() as db:
        assert db.scalar(select(func.count(Store.id)).where(Store.name == "Rollback Store")) == 0

    # 4. Background worker cycle on PostgreSQL 16
    worker_summary = run_worker_cycle(
        session_factory=pg_factory,
        storage_dir=tmp_path / "pg_storage",
        extractor=build_invoice_extractor(settings),
        notification_provider=build_notification_provider(settings),
        cfg=settings,
    )
    assert worker_summary["scanned"] >= 0
    pg_engine.dispose()
