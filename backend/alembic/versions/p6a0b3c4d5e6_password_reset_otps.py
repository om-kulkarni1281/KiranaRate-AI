"""Add password_reset_otps table for OTP-based password recovery."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "p6a0b3c4d5e6"
down_revision = "o5f9a2b3c4d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "password_reset_otps",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("otp_hash", sa.String(length=128), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False, server_default="password_reset"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reset_token_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_password_reset_otps_user_purpose_created",
        "password_reset_otps",
        ["user_id", "purpose", "created_at"],
    )
    op.create_index(
        "ix_password_reset_otps_expires_at",
        "password_reset_otps",
        ["expires_at"],
    )
    op.create_index(
        "ix_password_reset_otps_reset_token_hash",
        "password_reset_otps",
        ["reset_token_hash"],
    )


def downgrade() -> None:
    op.drop_index("ix_password_reset_otps_reset_token_hash", table_name="password_reset_otps")
    op.drop_index("ix_password_reset_otps_expires_at", table_name="password_reset_otps")
    op.drop_index("ix_password_reset_otps_user_purpose_created", table_name="password_reset_otps")
    op.drop_table("password_reset_otps")
