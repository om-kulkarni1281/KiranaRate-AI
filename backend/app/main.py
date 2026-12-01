"""KiranaIQ V2 FastAPI Application Entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.database import build_engine, build_session_factory


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


def create_app(custom_settings: Optional[Settings] = None) -> FastAPI:
    cfg = custom_settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        cfg.storage_path.mkdir(parents=True, exist_ok=True)
        yield
        application.state.engine.dispose()

    application = FastAPI(
        title=cfg.app_name,
        version="2.0.0-alpha",
        lifespan=lifespan,
    )

    engine = build_engine(cfg.v2_database_url)
    session_factory = build_session_factory(engine)
    application.state.settings = cfg
    application.state.engine = engine
    application.state.session_factory = session_factory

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

    return application


app = create_app()
