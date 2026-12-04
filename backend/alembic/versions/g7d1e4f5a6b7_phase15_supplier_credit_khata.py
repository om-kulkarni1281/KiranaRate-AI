"""Add supplier credit_days and invoice khata payment tracking columns.

Revision ID: g7d1e4f5a6b7
Revises: f6c0d3e4f5a6
Create Date: 2026-12-04 19:35:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "g7d1e4f5a6b7"
down_revision: Union[str, Sequence[str], None] = "f6c0d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    sup_cols = {c["name"] for c in inspector.get_columns("suppliers")}
    if "credit_days" not in sup_cols:
        op.add_column(
            "suppliers",
            sa.Column("credit_days", sa.Integer(), nullable=False, server_default="0"),
        )

    inv_cols = {c["name"] for c in inspector.get_columns("invoices")}
    if "payment_status" not in inv_cols:
        op.add_column(
            "invoices",
            sa.Column("payment_status", sa.String(length=16), nullable=False, server_default="UNPAID"),
        )
    if "paid_paise" not in inv_cols:
        op.add_column(
            "invoices",
            sa.Column("paid_paise", sa.Integer(), nullable=False, server_default="0"),
        )
    if "due_date" not in inv_cols:
        op.add_column("invoices", sa.Column("due_date", sa.Date(), nullable=True))
    if "paid_at" not in inv_cols:
        op.add_column("invoices", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    if "payment_note" not in inv_cols:
        op.add_column("invoices", sa.Column("payment_note", sa.String(length=200), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    inv_cols = {c["name"] for c in inspector.get_columns("invoices")}
    for col in ("payment_note", "paid_at", "due_date", "paid_paise", "payment_status"):
        if col in inv_cols:
            op.drop_column("invoices", col)
    sup_cols = {c["name"] for c in inspector.get_columns("suppliers")}
    if "credit_days" in sup_cols:
        op.drop_column("suppliers", "credit_days")
