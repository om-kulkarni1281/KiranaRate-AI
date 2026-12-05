"""Secure CLI provisioning utility for creating the platform Super Admin account."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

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


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision a KiranaIQ Super Admin account.")
    parser.add_argument("--username", required=True, help="Unique Super Admin username (3-32 chars).")
    parser.add_argument("--email", required=True, help="Super Admin email address.")
    parser.add_argument("--name", default="Platform Super Admin", help="Display name.")
    parser.add_argument(
        "--password-env",
        default="",
        help="Optional environment variable name holding the password (otherwise prompts securely).",
    )
    args = parser.parse_args()

    password = os.environ.get(args.password_env, "") if args.password_env else ""
    if not password:
        password = getpass.getpass("Super Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            return 1

    try:
        username_clean = validate_username(args.username)
        email_clean = validate_email_format(args.email)
        validate_password_strength(password)
    except ValueError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 1

    cfg = get_settings()
    engine = build_engine(cfg.v2_database_url)
    SessionLocal = build_session_factory(engine)
    try:
        with SessionLocal() as db:
            existing = db.scalar(
                select(User).where(
                    or_(
                        func.lower(User.username) == username_clean.lower(),
                        func.lower(User.email) == email_clean.lower(),
                    )
                )
            )
            if existing is not None:
                print(
                    f"Error: account '{existing.username}' ({existing.email}) already exists.",
                    file=sys.stderr,
                )
                return 1

            super_admin = User(
                store_id=None,
                owner_name=args.name.strip() or "Platform Super Admin",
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
            print(f"Created Super Admin account '{super_admin.username}' (id={super_admin.id}).")
            return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
