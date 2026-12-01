"""Authentication and single-admin first-time setup routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_app_settings,
    get_db,
    get_optional_user,
    get_or_create_csrf,
    require_csrf,
    require_current_user,
)
from app.core.config import Settings
from app.core.security import (
    enforce_rate_limit,
    generate_csrf_token,
    hash_password,
    login_lockout,
    validate_email_format,
    validate_password_strength,
    validate_username,
    verify_password,
)
from app.models import User
from app.schemas import AuthStatusResponse, LoginRequest, SetupRequest, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
) -> AuthStatusResponse:
    user_count = db.scalar(select(func.count()).select_from(User)) or 0
    csrf_token = get_or_create_csrf(request)
    return AuthStatusResponse(
        needs_setup=(user_count == 0),
        authenticated=(current_user is not None),
        user=UserOut.model_validate(current_user) if current_user else None,
        csrf_token=csrf_token,
    )


@router.post(
    "/setup",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def setup_initial_admin(
    payload: SetupRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> UserOut:
    enforce_rate_limit(
        request,
        scope="auth_setup",
        max_requests=cfg.rate_limit_auth_per_minute,
        enabled=cfg.rate_limit_enabled,
    )

    existing_count = db.scalar(select(func.count()).select_from(User)) or 0
    if existing_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial administrator setup is already complete.",
        )

    valid_u, u_err = validate_username(payload.username)
    if not valid_u:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=u_err)

    valid_e, e_err = validate_email_format(payload.email)
    if not valid_e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=e_err)

    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Passwords do not match.",
        )

    valid_p, p_err = validate_password_strength(payload.password)
    if not valid_p:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=p_err)

    user = User(
        username=payload.username.strip().lower(),
        email=payload.email.strip().lower(),
        password_hash=hash_password(payload.password),
        role="ADMIN",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Rotate CSRF token on privilege boundary change
    request.session["csrf_token"] = generate_csrf_token()
    return UserOut.model_validate(user)


@router.post(
    "/login",
    response_model=AuthStatusResponse,
    dependencies=[Depends(require_csrf)],
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> AuthStatusResponse:
    enforce_rate_limit(
        request,
        scope="auth_login",
        max_requests=cfg.rate_limit_auth_per_minute,
        enabled=cfg.rate_limit_enabled,
    )

    ident = payload.identifier.strip().lower()
    locked, retry_after = login_lockout.is_locked(ident)
    if locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed attempts.",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.scalar(
        select(User).where(
            or_(User.username == ident, User.email == ident),
            User.is_active.is_(True),
        )
    )
    if not user or not verify_password(payload.password, user.password_hash):
        login_lockout.record_failure(ident)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    login_lockout.record_success(ident)
    new_csrf = generate_csrf_token()
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["csrf_token"] = new_csrf

    return AuthStatusResponse(
        needs_setup=False,
        authenticated=True,
        user=UserOut.model_validate(user),
        csrf_token=new_csrf,
    )


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(request: Request) -> dict[str, str]:
    new_csrf = generate_csrf_token()
    request.session.clear()
    request.session["csrf_token"] = new_csrf
    return {"status": "logged_out", "csrf_token": new_csrf}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(require_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)
