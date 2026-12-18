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
    require_owner_or_admin,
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
from app.services.email_service import EmailProvider
from app.services.password_reset import (
    GENERIC_FORGOT_PASSWORD_MESSAGE,
    complete_password_reset,
    request_password_reset_otp,
    verify_password_reset_otp,
)
from app.services.platform_config import get_platform_config
from app.services.subscription_service import enforce_staff_quota
from app.schemas import (
    AuthStatusResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
    SetupRequest,
    StaffCreateRequest,
    StaffMemberOut,
    StaffStatusUpdateRequest,
    UserOut,
    VerifyResetOtpRequest,
    VerifyResetOtpResponse,
)
from app.services.telegram_linking import get_or_create_preferences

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
        impersonating=bool(request.session.get("impersonated_user_id") and current_user is not None),
        impersonated_store_name=request.session.get("impersonated_store_name") if current_user else None,
        user=_to_user_out(current_user) if current_user else None,
        csrf_token=csrf_token,
    )


@router.post(
    "/stop-impersonation",
    response_model=AuthStatusResponse,
    dependencies=[Depends(require_csrf)],
)
def stop_impersonation(
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> AuthStatusResponse:
    imp_store_id = request.session.pop("impersonated_store_id", None)
    request.session.pop("impersonated_user_id", None)
    request.session.pop("impersonated_store_name", None)
    request.session.pop("impersonation_expires_at", None)
    admin_uid = request.session.get("user_id")
    if admin_uid:
        record_audit_event(
            db,
            event_type="super_admin_impersonation_ended",
            user_id=int(admin_uid),
            store_id=int(imp_store_id) if imp_store_id else None,
            request=request,
        )
        db.commit()
    request.session["csrf_token"] = generate_csrf_token()
    current_user = get_optional_user(request=request, db=db)
    user_count = db.scalar(select(func.count()).select_from(User)) or 0
    return AuthStatusResponse(
        needs_setup=(user_count == 0),
        authenticated=(current_user is not None),
        allow_self_registration=cfg.allow_self_registration,
        impersonating=False,
        impersonated_store_name=None,
        user=_to_user_out(current_user) if current_user else None,
        csrf_token=request.session["csrf_token"],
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
    get_or_create_preferences(db, user_id=user.id, cfg=cfg)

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
    if not bool(get_platform_config(db, cfg)["allow_self_registration"]):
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
    get_or_create_preferences(db, user_id=user.id, cfg=cfg)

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

    if user.store_id is not None and (user.role or "").upper() != "SUPER_ADMIN":
        store_obj = db.scalar(select(Store).where(Store.id == user.store_id))
        if store_obj is not None and not store_obj.is_active:
            record_audit_event(
                db,
                event_type="login_blocked_inactive_store",
                user_id=user.id,
                store_id=user.store_id,
                request=request,
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This shop account is currently deactivated. Contact platform support.",
            )

    login_lockout.record_success(ident)
    record_audit_event(
        db,
        event_type="super_admin_login_success" if (user.role or "").upper() == "SUPER_ADMIN" else "login_success",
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


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    dependencies=[Depends(require_csrf)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> ForgotPasswordResponse:
    email_provider: EmailProvider = request.app.state.email_provider
    cooldown = request_password_reset_otp(
        db=db,
        cfg=cfg,
        email_provider=email_provider,
        raw_email=payload.email,
        request=request,
    )
    return ForgotPasswordResponse(
        message=GENERIC_FORGOT_PASSWORD_MESSAGE,
        cooldown_seconds=cooldown,
    )


@router.post(
    "/verify-reset-otp",
    response_model=VerifyResetOtpResponse,
    dependencies=[Depends(require_csrf)],
)
def verify_reset_otp(
    payload: VerifyResetOtpRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> VerifyResetOtpResponse:
    reset_token = verify_password_reset_otp(
        db=db,
        cfg=cfg,
        raw_email=payload.email,
        raw_otp=payload.otp,
        request=request,
    )
    return VerifyResetOtpResponse(verified=True, reset_token=reset_token)


@router.post(
    "/reset-password",
    response_model=ResetPasswordResponse,
    dependencies=[Depends(require_csrf)],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> ResetPasswordResponse:
    complete_password_reset(
        db=db,
        cfg=cfg,
        raw_email=payload.email,
        reset_token=payload.reset_token,
        otp=payload.otp,
        new_password=payload.new_password,
        confirm_password=payload.confirm_password,
        request=request,
    )
    new_csrf = generate_csrf_token()
    request.session.clear()
    request.session["csrf_token"] = new_csrf
    return ResetPasswordResponse(
        status="password_reset",
        message="Password reset successful. Sign in with your new password.",
    )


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


@router.patch("/profile", response_model=UserOut, dependencies=[Depends(require_csrf)])
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    current_user: User = Depends(require_current_user),
) -> UserOut:
    """Update display name, store name (owner/admin), or email (requires current password)."""
    enforce_rate_limit(
        request,
        scope="auth_profile_update",
        max_requests=cfg.rate_limit_auth_per_minute,
        enabled=cfg.rate_limit_enabled,
    )
    changed_fields: list[str] = []

    if payload.email is not None:
        norm_email = payload.email.strip().lower()
        ok_e, err_e = validate_email_format(norm_email)
        if not ok_e:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=err_e)
        if norm_email != (current_user.email or "").strip().lower():
            if not payload.current_password or not verify_password(
                payload.current_password, current_user.password_hash
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Current password is required to change your email address.",
                )
            conflict = db.scalar(
                select(User).where(
                    func.lower(User.email) == norm_email,
                    User.id != current_user.id,
                )
            )
            if conflict is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already registered to another account.",
                )
            current_user.email = norm_email
            changed_fields.append("email")

    if payload.owner_name is not None:
        clean_owner = payload.owner_name.strip()
        if len(clean_owner) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Name must be at least 2 characters.",
            )
        current_user.owner_name = clean_owner
        changed_fields.append("owner_name")

    if payload.store_name is not None and current_user.store_id is not None:
        if (current_user.role or "").upper() not in ("ADMIN", "OWNER", "STORE_OWNER"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only store owners or admins can rename the store.",
            )
        clean_store = payload.store_name.strip()
        if len(clean_store) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Store name must be at least 2 characters.",
            )
        store = db.scalar(select(Store).where(Store.id == current_user.store_id))
        if store is not None and store.name != clean_store:
            store.name = clean_store
            db.add(store)
            changed_fields.append("store_name")

    if changed_fields:
        db.add(current_user)
        record_audit_event(
            db,
            event_type="profile_updated",
            user_id=current_user.id,
            store_id=current_user.store_id,
            request=request,
            details={"fields": changed_fields},
        )
        db.commit()
        db.refresh(current_user)

    return _to_user_out(current_user)


@router.get("/staff", response_model=list[StaffMemberOut])
def list_staff_members(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_owner_or_admin),
) -> list[StaffMemberOut]:
    """List store-scoped staff accounts for the Store Owner / Admin."""
    stmt = (
        select(User)
        .where(User.store_id == current_user.store_id, User.role == "STAFF")
        .order_by(User.created_at.desc())
    )
    rows = db.scalars(stmt).all()
    return [
        StaffMemberOut(
            id=u.id,
            owner_name=u.owner_name,
            username=u.username,
            email=u.email,
            role=u.role,
            is_active=u.is_active,
            created_at=u.created_at,
        )
        for u in rows
    ]


@router.post(
    "/staff",
    response_model=StaffMemberOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def create_staff_member(
    payload: StaffCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_owner_or_admin),
) -> StaffMemberOut:
    """Create a store-scoped STAFF user who can upload and draft-review bills without approval rights."""
    enforce_staff_quota(db, current_user.store_id)
    username_clean, email_clean = _validate_credentials(
        payload.username, payload.email, payload.password, payload.confirm_password
    )
    existing = db.scalar(
        select(User).where(
            or_(
                func.lower(User.username) == username_clean.lower(),
                func.lower(User.email) == email_clean.lower(),
            )
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that username or email already exists.",
        )

    staff = User(
        store_id=current_user.store_id,
        owner_name=payload.full_name.strip(),
        username=username_clean,
        email=email_clean,
        password_hash=hash_password(payload.password),
        role="STAFF",
        is_active=True,
    )
    db.add(staff)
    db.flush()
    record_audit_event(
        db,
        event_type="staff_created",
        user_id=current_user.id,
        store_id=current_user.store_id,
        request=request,
        details={"staff_user_id": staff.id, "staff_username": staff.username},
    )
    db.commit()
    db.refresh(staff)
    return StaffMemberOut(
        id=staff.id,
        owner_name=staff.owner_name,
        username=staff.username,
        email=staff.email,
        role=staff.role,
        is_active=staff.is_active,
        created_at=staff.created_at,
    )


@router.patch(
    "/staff/{staff_id}",
    response_model=StaffMemberOut,
    dependencies=[Depends(require_csrf)],
)
def update_staff_status(
    staff_id: int,
    payload: StaffStatusUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_owner_or_admin),
) -> StaffMemberOut:
    """Activate or deactivate a store-scoped STAFF account (revoking sessions on deactivation)."""
    staff = db.scalar(
        select(User).where(
            User.id == staff_id,
            User.store_id == current_user.store_id,
            User.role == "STAFF",
        )
    )
    if staff is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff member not found.")
    staff.is_active = bool(payload.is_active)
    if not staff.is_active:
        staff.session_version = int(staff.session_version or 1) + 1
    db.add(staff)
    record_audit_event(
        db,
        event_type="staff_status_updated",
        user_id=current_user.id,
        store_id=current_user.store_id,
        request=request,
        details={"staff_user_id": staff.id, "is_active": staff.is_active},
    )
    db.commit()
    db.refresh(staff)
    return StaffMemberOut(
        id=staff.id,
        owner_name=staff.owner_name,
        username=staff.username,
        email=staff.email,
        role=staff.role,
        is_active=staff.is_active,
        created_at=staff.created_at,
    )
