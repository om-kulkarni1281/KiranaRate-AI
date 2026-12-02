"""phase12_stores_and_registration

Revision ID: d4a8b1c2e3f4
Revises: ced6f2a0b72f
Create Date: 2026-12-02 13:05:00.000000
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4a8b1c2e3f4"
down_revision: Union[str, Sequence[str], None] = "ced6f2a0b72f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stores",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("owner_name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("users", recreate="always") as batch_op:
        batch_op.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("owner_name", sa.String(length=120), nullable=True))
        batch_op.create_foreign_key("fk_users_store_id", "stores", ["store_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index("ix_users_store_id", ["store_id"], unique=False)

    with op.batch_alter_table(
        "suppliers",
        recreate="always",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        batch_op.drop_constraint("uq_suppliers_normalized_name", type_="unique")
        batch_op.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_suppliers_store_id", "stores", ["store_id"], ["id"], ondelete="CASCADE")
        batch_op.create_index("ix_suppliers_store_id", ["store_id"], unique=False)
        batch_op.create_unique_constraint("uq_suppliers_store_norm_name", ["store_id", "normalized_name"])

    op.drop_index("uq_products_name_unit", table_name="products")
    with op.batch_alter_table(
        "products",
        recreate="always",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch_op:
        batch_op.drop_constraint("uq_products_sku_code", type_="unique")
        batch_op.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_products_store_id", "stores", ["store_id"], ["id"], ondelete="CASCADE")
        batch_op.create_index("ix_products_store_id", ["store_id"], unique=False)
        batch_op.create_unique_constraint("uq_products_store_sku", ["store_id", "sku_code"])
    op.create_index(
        "uq_products_name_unit",
        "products",
        ["store_id", "normalized_name", "canonical_unit_key"],
        unique=True,
        sqlite_where=sa.text("normalized_name IS NOT NULL"),
    )

    op.drop_index("uq_invoices_active_sha256", table_name="invoices")
    with op.batch_alter_table("invoices", recreate="always") as batch_op:
        batch_op.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_invoices_store_id", "stores", ["store_id"], ["id"], ondelete="CASCADE")
        batch_op.create_index("ix_invoices_store_id", ["store_id"], unique=False)
    op.create_index(
        "uq_invoices_active_sha256",
        "invoices",
        ["store_id", "image_sha256"],
        unique=True,
        sqlite_where=sa.text("status != 'REJECTED'"),
    )

    for tbl in ("purchases", "price_alerts", "notification_logs"):
        with op.batch_alter_table(tbl, recreate="always") as batch_op:
            batch_op.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(f"fk_{tbl}_store_id", "stores", ["store_id"], ["id"], ondelete="CASCADE")
            batch_op.create_index(f"ix_{tbl}_store_id", ["store_id"], unique=False)

    # Preserve existing single-store data by backfilling a default Store record
    conn = op.get_bind()
    user_row = conn.execute(sa.text("SELECT id, username FROM users ORDER BY id ASC LIMIT 1")).fetchone()
    if user_row is not None:
        now = datetime.now(timezone.utc)
        conn.execute(
            sa.text(
                "INSERT INTO stores (name, owner_name, created_at, updated_at) VALUES (:n, :o, :c, :u)"
            ),
            {"n": "Default Kirana Store", "o": user_row[1], "c": now, "u": now},
        )
        store_id = conn.execute(sa.text("SELECT id FROM stores ORDER BY id DESC LIMIT 1")).scalar()
        if store_id is not None:
            for tbl in (
                "users",
                "suppliers",
                "products",
                "invoices",
                "purchases",
                "price_alerts",
                "notification_logs",
            ):
                conn.execute(
                    sa.text(f"UPDATE {tbl} SET store_id = :sid WHERE store_id IS NULL"),
                    {"sid": store_id},
                )


def downgrade() -> None:
    for tbl in ("notification_logs", "price_alerts", "purchases"):
        with op.batch_alter_table(tbl, recreate="always") as batch_op:
            batch_op.drop_index(f"ix_{tbl}_store_id")
            batch_op.drop_constraint(f"fk_{tbl}_store_id", type_="foreignkey")
            batch_op.drop_column("store_id")

    op.drop_index("uq_invoices_active_sha256", table_name="invoices")
    with op.batch_alter_table("invoices", recreate="always") as batch_op:
        batch_op.drop_index("ix_invoices_store_id")
        batch_op.drop_constraint("fk_invoices_store_id", type_="foreignkey")
        batch_op.drop_column("store_id")
    op.create_index(
        "uq_invoices_active_sha256",
        "invoices",
        ["image_sha256"],
        unique=True,
        sqlite_where=sa.text("status != 'REJECTED'"),
    )

    op.drop_index("uq_products_name_unit", table_name="products")
    with op.batch_alter_table("products", recreate="always") as batch_op:
        batch_op.drop_constraint("uq_products_store_sku", type_="unique")
        batch_op.drop_index("ix_products_store_id")
        batch_op.drop_constraint("fk_products_store_id", type_="foreignkey")
        batch_op.drop_column("store_id")
    op.create_index(
        "uq_products_name_unit",
        "products",
        ["normalized_name", "canonical_unit_key"],
        unique=True,
        sqlite_where=sa.text("normalized_name IS NOT NULL"),
    )

    with op.batch_alter_table("suppliers", recreate="always") as batch_op:
        batch_op.drop_constraint("uq_suppliers_store_norm_name", type_="unique")
        batch_op.drop_index("ix_suppliers_store_id")
        batch_op.drop_constraint("fk_suppliers_store_id", type_="foreignkey")
        batch_op.drop_column("store_id")

    with op.batch_alter_table("users", recreate="always") as batch_op:
        batch_op.drop_index("ix_users_store_id")
        batch_op.drop_constraint("fk_users_store_id", type_="foreignkey")
        batch_op.drop_column("owner_name")
        batch_op.drop_column("store_id")

    op.drop_table("stores")
