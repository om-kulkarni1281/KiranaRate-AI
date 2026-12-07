"""Add telegram_enabled flag on stores for Super Admin per-shop Telegram control.

Revision ID: m3d7e0f1a2b3
Revises: l2c6d9e0f1a2
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "m3d7e0f1a2b3"
down_revision = "l2c6d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("stores")}
    if "telegram_enabled" not in cols:
        op.add_column(
            "stores",
            sa.Column("telegram_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("stores")}
    if "telegram_enabled" in cols:
        op.drop_column("stores", "telegram_enabled")
