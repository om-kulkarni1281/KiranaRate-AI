"""Service health endpoint with database connectivity probe."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db
from app.core.config import Settings
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> HealthResponse:
    db_ok = False
    try:
        row = db.execute(text("SELECT 1")).scalar()
        db_ok = row == 1
    except Exception:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=cfg.app_name,
        environment=cfg.app_env,
        database="connected" if db_ok else "error",
        ai_provider=cfg.ai_provider,
        notification_provider=cfg.notification_provider,
        timestamp=datetime.now(timezone.utc),
    )
