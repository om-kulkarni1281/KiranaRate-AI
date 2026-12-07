"""Add observability_rollups table for persistent minute-level telemetry.

Revision ID: k1b5c8d9e0f1
Revises: j0a4b7c8d9e0
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "k1b5c8d9e0f1"
down_revision = "j0a4b7c8d9e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("observability_rollups"):
        op.create_table(
            "observability_rollups",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("bucket_ts", sa.DateTime(timezone=True), nullable=False, unique=True, index=True),
            sa.Column("api_requests", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("api_4xx", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("api_5xx", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("api_p50_ms", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
            sa.Column("api_p95_ms", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
            sa.Column("ai_calls", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("ai_succeeded", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("ai_failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("ai_error_categories_json", sa.Text(), nullable=True),
            sa.Column("telegram_polls", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("telegram_failures", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("worker_runs", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("worker_failures", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("observability_rollups"):
        op.drop_table("observability_rollups")
