"""FastAPI dependencies for DB sessions, authentication, and CSRF validation."""

from __future__ import annotations

import time
from typing import Generator, Optional

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db_session
from app.core.security import generate_csrf_token, validate_csrf_token
from app.models import Store, User


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Generator[Session, None, None]:
    yield from get_db_session(request.app.state.session_factory)


def get_or_create_csrf(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = generate_csrf_token()
        request.session["csrf_token"] = token
    return str(token)


def require_csrf(
    request: Request,
    x_csrf_token: Optional[str] = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    expected = request.session.get("csrf_token")
    if not validate_csrf_token(expected, x_csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
    if (
        request.session.get("impersonated_user_id")
        and request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.url.path not in ("/api/v1/auth/stop-impersonation", "/api/v1/auth/logout")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Support view is read-only. Exit support view to make changes.",
        )


def get_optional_user(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[User]:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    user = db.scalar(select(User).where(User.id == int(user_id), User.is_active.is_(True)))
    session_ver = request.session.get("session_version")
    if not user or session_ver is None or int(session_ver) != int(user.session_version):
        request.session.pop("user_id", None)
        request.session.pop("session_version", None)
        return None
    if user.store_id is not None and (user.role or "").upper() != "SUPER_ADMIN":
        store_active = db.scalar(select(Store.is_active).where(Store.id == user.store_id))
        if store_active is False:
            request.session.pop("user_id", None)
            request.session.pop("session_version", None)
            return None
    if (user.role or "").upper() == "SUPER_ADMIN" and request.session.get("impersonated_user_id"):
        exp = int(request.session.get("impersonation_expires_at") or 0)
        if exp <= int(time.time()):
            for k in ("impersonated_user_id", "impersonated_store_id", "impersonated_store_name", "impersonation_expires_at"):
                request.session.pop(k, None)
            return user
        imp_user = db.scalar(
            select(User).where(
                User.id == int(request.session["impersonated_user_id"]),
                User.is_active.is_(True),
            )
        )
        if imp_user is not None:
            return imp_user
    return user


def require_current_user(
    user: Optional[User] = Depends(get_optional_user),
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def require_owner_or_admin(
    user: User = Depends(require_current_user),
) -> User:
    if (user.role or "").upper() not in ("ADMIN", "OWNER", "STORE_OWNER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner or admin permissions required for this action.",
        )
    return user


def require_super_admin(
    user: User = Depends(require_current_user),
) -> User:
    if (user.role or "").upper() != "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin privileges required.",
        )
    return user
