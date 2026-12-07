"""Add subscription_plans and store_subscriptions tables for P3 SaaS quotas.

Revision ID: l2c6d9e0f1a2
Revises: k1b5c8d9e0f1
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "l2c6d9e0f1a2"
down_revision = "k1b5c8d9e0f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("subscription_plans"):
        op.create_table(
            "subscription_plans",
            sa.Column("code", sa.String(length=32), primary_key=True),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("monthly_invoice_limit", sa.Integer(), nullable=True),
            sa.Column("max_staff_users", sa.Integer(), nullable=True),
            sa.Column("storage_limit_mb", sa.Integer(), nullable=True),
            sa.Column(
                "advanced_features_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        )
        op.bulk_insert(
            sa.table(
                "subscription_plans",
                sa.column("code", sa.String),
                sa.column("name", sa.String),
                sa.column("monthly_invoice_limit", sa.Integer),
                sa.column("max_staff_users", sa.Integer),
                sa.column("storage_limit_mb", sa.Integer),
                sa.column("advanced_features_enabled", sa.Boolean),
                sa.column("is_active", sa.Boolean),
            ),
            [
                {
                    "code": "FREE",
                    "name": "Free",
                    "monthly_invoice_limit": 50,
                    "max_staff_users": 2,
                    "storage_limit_mb": 100,
                    "advanced_features_enabled": False,
                    "is_active": True,
                },
                {
                    "code": "STARTER",
                    "name": "Starter",
                    "monthly_invoice_limit": 250,
                    "max_staff_users": 5,
                    "storage_limit_mb": 500,
                    "advanced_features_enabled": True,
                    "is_active": True,
                },
                {
                    "code": "PRO",
                    "name": "Pro",
                    "monthly_invoice_limit": 1000,
                    "max_staff_users": 15,
                    "storage_limit_mb": 2048,
                    "advanced_features_enabled": True,
                    "is_active": True,
                },
                {
                    "code": "ENTERPRISE",
                    "name": "Enterprise",
                    "monthly_invoice_limit": None,
                    "max_staff_users": None,
                    "storage_limit_mb": 10240,
                    "advanced_features_enabled": True,
                    "is_active": True,
                },
            ],
        )

    if not inspector.has_table("store_subscriptions"):
        op.create_table(
            "store_subscriptions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "store_id",
                sa.Integer(),
                sa.ForeignKey("stores.id", ondelete="CASCADE"),
                nullable=False,
                unique=True,
                index=True,
            ),
            sa.Column(
                "plan_code",
                sa.String(length=32),
                sa.ForeignKey("subscription_plans.code", ondelete="RESTRICT"),
                nullable=False,
                server_default="FREE",
            ),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
            sa.Column("custom_invoice_limit", sa.Integer(), nullable=True),
            sa.Column("custom_staff_limit", sa.Integer(), nullable=True),
            sa.Column("custom_storage_limit_mb", sa.Integer(), nullable=True),
            sa.Column("period_start_ym", sa.String(length=7), nullable=False),
            sa.Column("invoices_used_in_period", sa.Integer(), nullable=False, server_default="0"),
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
    if inspector.has_table("store_subscriptions"):
        op.drop_table("store_subscriptions")
    if inspector.has_table("subscription_plans"):
        op.drop_table("subscription_plans")
