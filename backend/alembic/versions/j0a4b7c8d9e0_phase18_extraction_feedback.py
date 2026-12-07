"""Add extraction_feedback table for field-level AI accuracy telemetry.

Revision ID: j0a4b7c8d9e0
Revises: i9f3a6b7c8d9
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "j0a4b7c8d9e0"
down_revision = "i9f3a6b7c8d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("extraction_feedback"):
        op.create_table(
            "extraction_feedback",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "invoice_id",
                sa.Integer(),
                sa.ForeignKey("invoices.id", ondelete="CASCADE"),
                nullable=False,
                unique=True,
            ),
            sa.Column(
                "store_id",
                sa.Integer(),
                sa.ForeignKey("stores.id", ondelete="CASCADE"),
                nullable=True,
                index=True,
            ),
            sa.Column("supplier_name_normalized", sa.String(length=160), nullable=True, index=True),
            sa.Column("supplier_corrected", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("invoice_number_corrected", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("invoice_date_corrected", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("total_amount_corrected", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("total_lines", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("corrected_lines_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("accuracy_score_pct", sa.Numeric(5, 2), nullable=False, server_default="100.00"),
            sa.Column("corrections_json", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.current_timestamp(),
                index=True,
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("extraction_feedback"):
        op.drop_table("extraction_feedback")
