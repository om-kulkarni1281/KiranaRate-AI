"""Add is_active flag on stores for Super Admin shop activation/deactivation.

Revision ID: h8e2f5a6b7c8
Revises: g7d1e4f5a6b7
Create Date: 2026-12-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "h8e2f5a6b7c8"
down_revision = "g7d1e4f5a6b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("stores")}
    if "is_active" not in cols:
        op.add_column(
            "stores",
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("stores")}
    if "is_active" in cols:
        op.drop_column("stores", "is_active")
