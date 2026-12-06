"""Secure CLI provisioning utility for creating the platform Super Admin account."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path
from typing import Optional, Tuple

from sqlalchemy import func, or_, select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.database import build_engine, build_session_factory  # noqa: E402
from app.core.security import (  # noqa: E402
    hash_password,
    validate_email_format,
    validate_password_strength,
    validate_username,
)
from app.models import User  # noqa: E402
from app.services.audit_log import record_audit_event  # noqa: E402


def provision_super_admin(
    *,
    username: str,
    email: str,
    password: str,
    name: str = "Platform Super Admin",
    database_url: Optional[str] = None,
) -> Tuple[bool, str]:
    """Validate inputs and create a store-independent SUPER_ADMIN account."""
    username_clean = (username or "").strip().lower()
    email_clean = (email or "").strip().lower()

    ok_u, err_u = validate_username(username_clean)
    if not ok_u:
        return False, f"Validation error: {err_u}"

    ok_e, err_e = validate_email_format(email_clean)
    if not ok_e:
        return False, f"Validation error: {err_e}"

    ok_p, err_p = validate_password_strength(password)
    if not ok_p:
        return False, f"Validation error: {err_p}"

    db_url = database_url or get_settings().v2_database_url
    engine = build_engine(db_url)
    SessionLocal = build_session_factory(engine)
    try:
        with SessionLocal() as db:
            existing = db.scalar(
                select(User).where(
                    or_(
                        func.lower(User.username) == username_clean,
                        func.lower(User.email) == email_clean,
                    )
                )
            )
            if existing is not None:
                return (
                    False,
                    f"Error: account '{existing.username}' ({existing.email}) already exists.",
                )

            super_admin = User(
                store_id=None,
                owner_name=(name or "").strip() or "Platform Super Admin",
                username=username_clean,
                email=email_clean,
                password_hash=hash_password(password),
                role="SUPER_ADMIN",
                is_active=True,
            )
            db.add(super_admin)
            db.flush()
            record_audit_event(
                db,
                event_type="super_admin_provisioned",
                user_id=super_admin.id,
                store_id=None,
                details={"username": super_admin.username},
            )
            db.commit()
            return True, f"Created Super Admin account '{super_admin.username}' (id={super_admin.id})."
    finally:
        engine.dispose()


def promote_existing_to_super_admin(
    *,
    username: str,
    email: Optional[str] = None,
    database_url: Optional[str] = None,
) -> Tuple[bool, str]:
    """Upgrade an existing user account to SUPER_ADMIN without altering password or shop data."""
    username_clean = (username or "").strip().lower()
    email_clean = (email or "").strip().lower() if email else None
    if not username_clean:
        return False, "Validation error: username is required."

    db_url = database_url or get_settings().v2_database_url
    engine = build_engine(db_url)
    SessionLocal = build_session_factory(engine)
    try:
        with SessionLocal() as db:
            stmt = select(User).where(func.lower(User.username) == username_clean)
            if email_clean:
                stmt = stmt.where(func.lower(User.email) == email_clean)
            user = db.scalar(stmt)
            if user is None:
                return False, f"Error: matching user '{username_clean}' not found."
            prev_role = user.role
            if (prev_role or "").upper() == "SUPER_ADMIN":
                return True, f"Account '{user.username}' (id={user.id}) is already SUPER_ADMIN."

            user.role = "SUPER_ADMIN"
            user.is_active = True
            user.session_version = int(user.session_version or 1) + 1
            db.add(user)
            record_audit_event(
                db,
                event_type="super_admin_promoted",
                user_id=user.id,
                store_id=user.store_id,
                details={"username": user.username, "previous_role": prev_role},
            )
            db.commit()
            return (
                True,
                f"Upgraded '{user.username}' (id={user.id}, store_id={user.store_id}) from {prev_role} to SUPER_ADMIN.",
            )
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision or promote a KiranaIQ Super Admin account.")
    parser.add_argument("--username", required=True, help="Unique Super Admin username (3-32 chars).")
    parser.add_argument("--email", default="", help="Super Admin email address (required for new accounts).")
    parser.add_argument("--name", default="Platform Super Admin", help="Display name.")
    parser.add_argument(
        "--promote-existing",
        action="store_true",
        help="Upgrade an existing account to SUPER_ADMIN while preserving password and shop data.",
    )
    parser.add_argument(
        "--password-env",
        default="",
        help="Optional environment variable name holding the password (otherwise prompts securely).",
    )
    args = parser.parse_args()

    if args.promote_existing:
        ok, msg = promote_existing_to_super_admin(
            username=args.username,
            email=args.email or None,
        )
        if not ok:
            print(msg, file=sys.stderr)
            return 1
        print(msg)
        return 0

    if not args.email:
        print("Error: --email is required when creating a new Super Admin account.", file=sys.stderr)
        return 1

    password = os.environ.get(args.password_env, "") if args.password_env else ""
    if not password:
        password = getpass.getpass("Super Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            return 1

    ok, msg = provision_super_admin(
        username=args.username,
        email=args.email,
        password=password,
        name=args.name,
    )
    if not ok:
        print(msg, file=sys.stderr)
        return 1
    print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
