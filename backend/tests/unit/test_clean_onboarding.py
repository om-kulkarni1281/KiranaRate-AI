"""Tests for safe V2-only clean store onboarding reset script."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.reset_v2_store import main as reset_main, reset_v2_store


def test_reset_v2_store_requires_confirm_and_protects_v1(tmp_path: Path) -> None:
    rc = reset_main(["--db-path", str(tmp_path / "kiranaiq_v2.db")])
    assert rc == 2

    with pytest.raises(ValueError, match="protected V1"):
        reset_v2_store(
            db_path=tmp_path / "bills.db",
            storage_dir=tmp_path / "storage",
            create_backup=False,
        )


def test_reset_v2_store_wipes_data_creates_backup_and_restores_setup_state(
    migrated_db_url: str, tmp_path: Path
) -> None:
    db_file = Path(migrated_db_url.removeprefix("sqlite:///"))
    storage_dir = tmp_path / "storage" / "invoices"
    backup_dir = tmp_path / "backups"
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / "sample.png").write_bytes(b"fake-img")

    cfg = Settings(
        app_env="test",
        secret_key="onboarding-test-secret-key-at-least-32",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(storage_dir),
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        csrf = client.get("/api/v1/auth/status").json()["csrf_token"]
        su = client.post(
            "/api/v1/auth/setup",
            headers={"X-CSRF-Token": csrf},
            json={
                "username": "owner1",
                "email": "owner1@kiranaiq.in",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
        )
        assert su.status_code == 201
        assert client.get("/api/v1/auth/status").json()["needs_setup"] is False

    res = reset_v2_store(
        db_path=db_file,
        storage_dir=storage_dir,
        backup_dir=backup_dir,
        create_backup=True,
    )
    assert res["db_reset"] is True
    assert res["removed_files"] == 1
    assert res["backup_file"] is not None
    assert Path(str(res["backup_file"])).is_file()
    assert list(storage_dir.glob("*")) == []

    # After reset, app cleanly returns needs_setup=True for onboarding
    with TestClient(create_app(cfg)) as fresh_client:
        assert fresh_client.get("/api/v1/auth/status").json()["needs_setup"] is True
