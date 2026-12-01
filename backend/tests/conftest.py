"""Pytest fixtures for KiranaIQ V2 backend tests."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import login_lockout, rate_limiter
from app.main import create_app


@pytest.fixture(autouse=True)
def reset_security_state() -> None:
    rate_limiter.reset()
    login_lockout.reset()


@pytest.fixture()
def test_db_url(tmp_path: Path) -> str:
    db_file = tmp_path / "test_v2.db"
    return f"sqlite:///{db_file.as_posix()}"


@pytest.fixture()
def migrated_db_url(test_db_url: str, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("V2_DATABASE_URL", test_db_url)
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
    command.upgrade(cfg, "head")
    return test_db_url


@pytest.fixture()
def client(migrated_db_url: str, tmp_path: Path) -> Generator[TestClient, None, None]:
    settings = Settings(
        app_env="test",
        secret_key="test-secret-key-at-least-32-chars-long",
        v2_database_url=migrated_db_url,
        v2_storage_dir=str(tmp_path / "storage" / "invoices"),
        rate_limit_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
