"""KiranaIQ V2 FastAPI Application Entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.catalog import router as catalog_router
from app.api.routes.health import router as health_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.invoices import router as invoices_router
from app.api.routes.ledger import router as ledger_router
from app.api.routes.notifications import router as notifications_router
from app.core.config import Settings, get_settings
from app.core.database import build_engine, build_session_factory
from app.providers.ai import InvoiceExtractor, build_invoice_extractor
from app.providers.notifications import NotificationProvider, build_notification_provider
from app.services.notification_service import recover_interrupted_notifications
from app.services.scan_worker import recover_interrupted_scans


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


def create_app(
    custom_settings: Optional[Settings] = None,
    custom_extractor: Optional[InvoiceExtractor] = None,
    custom_notification_provider: Optional[NotificationProvider] = None,
) -> FastAPI:
    cfg = custom_settings or get_settings()

    engine = build_engine(cfg.v2_database_url)
    session_factory = build_session_factory(engine)
    extractor = custom_extractor or build_invoice_extractor(cfg)
    notification_provider = custom_notification_provider or build_notification_provider(cfg)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        cfg.storage_path.mkdir(parents=True, exist_ok=True)
        try:
            with session_factory() as db:
                recover_interrupted_scans(db)
                recover_interrupted_notifications(db)
        except Exception:
            # Database may not yet be migrated prior to initial alembic upgrade
            pass
        yield
        application.state.engine.dispose()

    application = FastAPI(
        title=cfg.app_name,
        version="2.0.0-alpha",
        lifespan=lifespan,
    )

    application.state.settings = cfg
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.extractor = extractor
    application.state.notification_provider = notification_provider

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        SessionMiddleware,
        secret_key=cfg.secret_key,
        session_cookie="kiranaiq_v2_session",
        max_age=cfg.session_max_age_seconds,
        same_site="lax",
        https_only=cfg.is_production,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    application.include_router(health_router)
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(invoices_router, prefix="/api/v1")
    application.include_router(catalog_router, prefix="/api/v1")
    application.include_router(ledger_router, prefix="/api/v1")
    application.include_router(intelligence_router, prefix="/api/v1")
    application.include_router(notifications_router, prefix="/api/v1")

    return application


app = create_app()
