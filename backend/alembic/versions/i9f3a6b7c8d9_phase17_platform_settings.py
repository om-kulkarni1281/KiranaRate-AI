"""Add platform_settings table for Super Admin governance configuration.

Revision ID: i9f3a6b7c8d9
Revises: h8e2f5a6b7c8
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "i9f3a6b7c8d9"
down_revision = "h8e2f5a6b7c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("platform_settings"):
        op.create_table(
            "platform_settings",
            sa.Column("key", sa.String(length=80), primary_key=True),
            sa.Column("value_json", sa.Text(), nullable=False),
            sa.Column(
                "updated_by",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("platform_settings"):
        op.drop_table("platform_settings")
