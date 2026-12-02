"""Add session_version column to users for server-side session revocation.

Revision ID: e5b9c2d3f4a5
Revises: d4a8b1c2e3f4
Create Date: 2026-12-02 21:00:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e5b9c2d3f4a5"
down_revision: Union[str, Sequence[str], None] = "d4a8b1c2e3f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("users")}
    if "session_version" not in cols:
        op.add_column(
            "users",
            sa.Column("session_version", sa.Integer(), nullable=False, server_default="1"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("users")}
    if "session_version" in cols:
        op.drop_column("users", "session_version")
