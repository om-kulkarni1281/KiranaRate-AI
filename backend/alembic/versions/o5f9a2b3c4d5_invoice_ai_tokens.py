"""Add ai_input_tokens and ai_output_tokens columns to invoices."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "o5f9a2b3c4d5"
down_revision = "n4e8f1a2b3c4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("ai_input_tokens", sa.Integer(), nullable=True))
    op.add_column("invoices", sa.Column("ai_output_tokens", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "ai_output_tokens")
    op.drop_column("invoices", "ai_input_tokens")
