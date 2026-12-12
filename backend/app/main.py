"""KiranaIQ V2 FastAPI Application Entrypoint."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress
from typing import Optional

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.catalog import router as catalog_router
from app.api.routes.health import router as health_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.invoices import router as invoices_router
from app.api.routes.ledger import router as ledger_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.super_admin import router as super_admin_router
from app.api.routes.whatsapp import router as whatsapp_router
from app.core.config import Settings, get_settings
from app.core.database import build_engine, build_session_factory
from app.core.metrics import runtime_metrics
from app.providers.ai import InvoiceExtractor, build_invoice_extractor
from app.providers.notifications import NotificationProvider, build_notification_provider
from app.services.email_service import EmailProvider, build_email_provider
from app.services.notification_service import (
    deliver_pending_notifications,
    recover_interrupted_notifications,
)
from app.services.observability_persistence import flush_runtime_metrics_to_db
from app.services.platform_config import is_maintenance_mode_active
from app.services.scan_worker import recover_interrupted_scans
from app.services.telegram_linking import process_telegram_updates_once

logger = logging.getLogger(__name__)


def _configure_app_logging() -> None:
    app_logger = logging.getLogger("app")
    if app_logger.level == logging.NOTSET:
        app_logger.setLevel(logging.INFO)
    root_logger = logging.getLogger()
    if not app_logger.handlers and not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
        app_logger.addHandler(handler)


_configure_app_logging()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        t0 = time.perf_counter()
        path = request.url.path
        if (
            path.startswith("/api/v1/")
            and not path.startswith("/api/v1/auth")
            and not path.startswith("/api/v1/super-admin")
            and not path.startswith("/api/v1/notifications/telegram/webhook")
        ):
            session_factory = getattr(request.app.state, "session_factory", None)
            if session_factory is not None:
                maint_on, maint_msg = is_maintenance_mode_active(session_factory)
                if maint_on:
                    response = JSONResponse(
                        status_code=503,
                        content={"detail": maint_msg or "Platform maintenance in progress."},
                    )
                    duration_ms = (time.perf_counter() - t0) * 1000.0
                    runtime_metrics.record_http_request(
                        duration_ms, response.status_code, method=request.method, path=path
                    )
                    return response

        response = await call_next(request)
        duration_ms = (time.perf_counter() - t0) * 1000.0
        runtime_metrics.record_http_request(
            duration_ms,
            response.status_code,
            method=request.method,
            path=path,
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(self), microphone=(), geolocation=(), payment=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'",
        )
        cfg: Optional[Settings] = getattr(request.app.state, "settings", None)
        if cfg is not None and cfg.effective_session_https_only:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
        if duration_ms > 1000.0:
            logger.warning("Slow request %s %s took %.1fms (status=%s)", request.method, request.url.path, duration_ms, response.status_code)
        return response


def create_app(
    custom_settings: Optional[Settings] = None,
    custom_extractor: Optional[InvoiceExtractor] = None,
    custom_notification_provider: Optional[NotificationProvider] = None,
    custom_email_provider: Optional[EmailProvider] = None,
) -> FastAPI:
    cfg = custom_settings or get_settings()

    engine = build_engine(cfg.v2_database_url)
    session_factory = build_session_factory(engine)
    extractor = custom_extractor or build_invoice_extractor(cfg)
    notification_provider = custom_notification_provider or build_notification_provider(cfg)
    email_provider = custom_email_provider or build_email_provider(cfg)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        cfg.storage_path.mkdir(parents=True, exist_ok=True)
        summary_fn = getattr(email_provider, "diagnostic_summary", None)
        if callable(summary_fn):
            logger.info("Startup SMTP status: %s", summary_fn())
        else:
            logger.info("Startup SMTP status: configured=%s", email_provider.is_configured())
        try:
            with session_factory() as db:
                recover_interrupted_scans(db)
                recover_interrupted_notifications(db)
        except Exception:
            # Database may not yet be migrated prior to initial alembic upgrade
            pass

        sweep_task: Optional[asyncio.Task[None]] = None
        if cfg.notification_sweep_enabled and cfg.app_env.lower() != "test":
            interval = max(5, int(cfg.notification_sweep_interval_seconds))

            async def _notification_sweep_loop() -> None:
                while True:
                    await asyncio.sleep(interval)
                    sweep_t0 = time.perf_counter()
                    try:
                        if cfg.telegram_polling_enabled and cfg.notification_provider.lower() == "telegram":
                            def _poll_updates() -> None:
                                with session_factory() as db:
                                    process_telegram_updates_once(
                                        db,
                                        provider=notification_provider,
                                        session_factory=session_factory,
                                        storage_dir=cfg.storage_path,
                                        extractor=extractor,
                                        max_upload_bytes=cfg.max_upload_size_mb * 1024 * 1024,
                                    )

                            try:
                                await asyncio.to_thread(_poll_updates)
                                runtime_metrics.record_telegram_poll()
                            except Exception as poll_exc:
                                runtime_metrics.record_telegram_poll(error=str(poll_exc))
                                raise
                        await asyncio.to_thread(
                            deliver_pending_notifications,
                            session_factory=session_factory,
                            provider=notification_provider,
                            cfg=cfg,
                        )
                        runtime_metrics.record_notification_sweep(
                            duration_ms=(time.perf_counter() - sweep_t0) * 1000.0
                        )
                    except Exception as exc:
                        runtime_metrics.record_notification_sweep(
                            error=str(exc),
                            duration_ms=(time.perf_counter() - sweep_t0) * 1000.0,
                        )
                        logger.warning("Periodic notification sweep failed safely: %s", exc)
                    try:
                        def _flush_metrics() -> None:
                            with session_factory() as db:
                                flush_runtime_metrics_to_db(db)

                        await asyncio.to_thread(_flush_metrics)
                    except Exception:
                        pass

            sweep_task = asyncio.create_task(_notification_sweep_loop())

        try:
            yield
        finally:
            if sweep_task is not None:
                sweep_task.cancel()
                with suppress(asyncio.CancelledError):
                    await sweep_task
            try:
                with session_factory() as db:
                    flush_runtime_metrics_to_db(db)
            except Exception:
                pass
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
    application.state.email_provider = email_provider

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        SessionMiddleware,
        secret_key=cfg.secret_key,
        session_cookie="kiranaiq_v2_session",
        max_age=cfg.session_max_age_seconds,
        same_site="lax",
        https_only=cfg.effective_session_https_only,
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
    application.include_router(super_admin_router, prefix="/api/v1")
    application.include_router(whatsapp_router)

    return application


app = create_app()
