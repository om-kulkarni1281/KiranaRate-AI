"""Add subscription_payments table for B2B renewal ledger."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "n4e8f1a2b3c4"
down_revision = "m3d7e0f1a2b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subscription_payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("plan_code", sa.String(length=32), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("payment_reference", sa.String(length=120), nullable=False),
        sa.Column("gst_invoice_number", sa.String(length=64), nullable=True),
        sa.Column("valid_until", sa.String(length=10), nullable=False),
        sa.Column("notes", sa.String(length=240), nullable=True),
        sa.Column("recorded_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_subscription_payments_store_id",
        "subscription_payments",
        ["store_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_subscription_payments_store_id", table_name="subscription_payments")
    op.drop_table("subscription_payments")
