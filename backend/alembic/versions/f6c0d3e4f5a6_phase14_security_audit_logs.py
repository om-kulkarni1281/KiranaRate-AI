"""Create security_audit_logs table for append-only security event tracking.

Revision ID: f6c0d3e4f5a6
Revises: e5b9c2d3f4a5
Create Date: 2026-12-02 21:06:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f6c0d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "e5b9c2d3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "security_audit_logs" not in set(inspector.get_table_names()):
        op.create_table(
            "security_audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("store_id", sa.Integer(), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("detail_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_security_audit_logs_store_id", "security_audit_logs", ["store_id"])
        op.create_index("ix_security_audit_logs_user_id", "security_audit_logs", ["user_id"])
        op.create_index("ix_security_audit_logs_event_type", "security_audit_logs", ["event_type"])
        op.create_index("ix_security_audit_logs_created_at", "security_audit_logs", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "security_audit_logs" in set(inspector.get_table_names()):
        op.drop_table("security_audit_logs")
