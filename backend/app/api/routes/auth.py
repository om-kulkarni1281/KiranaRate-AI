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
from app.models import Store, User
from app.services.audit_log import record_audit_event
from app.schemas import (
    AuthStatusResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    SetupRequest,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        store_id=user.store_id,
        store_name=user.store.name if user.store else None,
        owner_name=user.owner_name,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _validate_credentials(username: str, email: str, password: str, confirm_password: str) -> tuple[str, str]:
    valid_u, u_err = validate_username(username)
    if not valid_u:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=u_err)

    valid_e, e_err = validate_email_format(email)
    if not valid_e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=e_err)

    if password != confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Passwords do not match.",
        )

    valid_p, p_err = validate_password_strength(password)
    if not valid_p:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=p_err)

    return username.strip().lower(), email.strip().lower()


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    current_user: User | None = Depends(get_optional_user),
) -> AuthStatusResponse:
    user_count = db.scalar(select(func.count()).select_from(User)) or 0
    csrf_token = get_or_create_csrf(request)
    return AuthStatusResponse(
        needs_setup=(user_count == 0),
        authenticated=(current_user is not None),
        allow_self_registration=cfg.allow_self_registration,
        user=_to_user_out(current_user) if current_user else None,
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

    norm_user, norm_email = _validate_credentials(
        payload.username, payload.email, payload.password, payload.confirm_password
    )

    store = Store(name="Primary Store", owner_name=norm_user)
    db.add(store)
    db.flush()

    user = User(
        store_id=store.id,
        owner_name=norm_user,
        username=norm_user,
        email=norm_email,
        password_hash=hash_password(payload.password),
        role="ADMIN",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Rotate CSRF token on privilege boundary change
    request.session["csrf_token"] = generate_csrf_token()
    return _to_user_out(user)


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def register_store_owner(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> UserOut:
    """Register a new store owner account with an isolated Store record."""
    if not cfg.allow_self_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled by the workspace administrator.",
        )

    enforce_rate_limit(
        request,
        scope="auth_register",
        max_requests=cfg.rate_limit_auth_per_minute,
        enabled=cfg.rate_limit_enabled,
    )

    store_name = " ".join(payload.store_name.split())
    owner_name = " ".join(payload.owner_name.split())
    if len(store_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Store name must be at least 2 characters.",
        )
    if len(owner_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Owner name must be at least 2 characters.",
        )

    norm_user, norm_email = _validate_credentials(
        payload.username, payload.email, payload.password, payload.confirm_password
    )

    existing = db.scalar(
        select(User).where(or_(User.username == norm_user, User.email == norm_email))
    )
    if existing is not None:
        if existing.email == norm_email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this username already exists.",
        )

    store = Store(name=store_name, owner_name=owner_name)
    db.add(store)
    db.flush()

    user = User(
        store_id=store.id,
        owner_name=owner_name,
        username=norm_user,
        email=norm_email,
        password_hash=hash_password(payload.password),
        role="STORE_OWNER",
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        event_type="store_registered",
        user_id=user.id,
        store_id=store.id,
        request=request,
        details={"username": norm_user, "store_name": store_name},
    )
    db.commit()
    db.refresh(user)

    request.session["csrf_token"] = generate_csrf_token()
    return _to_user_out(user)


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
        record_audit_event(
            db,
            event_type="login_failed",
            user_id=user.id if user else None,
            store_id=user.store_id if user else None,
            request=request,
            details={"identifier": ident[:64]},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    login_lockout.record_success(ident)
    record_audit_event(
        db,
        event_type="login_success",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
        commit=True,
    )
    new_csrf = generate_csrf_token()
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["session_version"] = int(user.session_version)
    request.session["csrf_token"] = new_csrf

    return AuthStatusResponse(
        needs_setup=False,
        authenticated=True,
        user=_to_user_out(user),
        csrf_token=new_csrf,
    )


@router.post("/change-password", dependencies=[Depends(require_csrf)])
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    current_user: User = Depends(require_current_user),
) -> dict[str, str]:
    """Verify current password, update hash, and revoke all other active sessions."""
    enforce_rate_limit(
        request,
        scope="auth_change_password",
        max_requests=cfg.rate_limit_auth_per_minute,
        enabled=cfg.rate_limit_enabled,
    )
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )
    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password and confirmation do not match.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password must be different from your current password.",
        )
    ok_pw, msg_pw = validate_password_strength(payload.new_password)
    if not ok_pw:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=msg_pw)

    current_user.password_hash = hash_password(payload.new_password)
    current_user.session_version = int(current_user.session_version) + 1
    db.add(current_user)
    record_audit_event(
        db,
        event_type="password_changed",
        user_id=current_user.id,
        store_id=current_user.store_id,
        request=request,
    )
    db.commit()
    db.refresh(current_user)

    new_csrf = generate_csrf_token()
    request.session["user_id"] = current_user.id
    request.session["session_version"] = int(current_user.session_version)
    request.session["csrf_token"] = new_csrf
    return {"status": "password_changed", "csrf_token": new_csrf}


@router.post("/logout-all", dependencies=[Depends(require_csrf)])
def logout_all_sessions(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_current_user),
) -> dict[str, str]:
    """Increment session_version to invalidate every active session for this user."""
    current_user.session_version = int(current_user.session_version) + 1
    db.add(current_user)
    record_audit_event(
        db,
        event_type="logout_all_sessions",
        user_id=current_user.id,
        store_id=current_user.store_id,
        request=request,
    )
    db.commit()

    new_csrf = generate_csrf_token()
    request.session.clear()
    request.session["csrf_token"] = new_csrf
    return {"status": "logged_out_all", "csrf_token": new_csrf}


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(request: Request) -> dict[str, str]:
    new_csrf = generate_csrf_token()
    request.session.clear()
    request.session["csrf_token"] = new_csrf
    return {"status": "logged_out", "csrf_token": new_csrf}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(require_current_user)) -> UserOut:
    return _to_user_out(current_user)
