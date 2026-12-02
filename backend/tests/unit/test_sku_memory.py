"""Unit tests for supplier-specific SKU memory matching."""

from __future__ import annotations

from decimal import Decimal

from app.core.database import build_engine, build_session_factory
from app.models import Invoice, InvoiceLine, InvoiceStatus, Product, Supplier
from app.services.sku_matcher import build_sku_memory_lookup, suggest_product_match


def test_supplier_specific_sku_memory_overrides_fuzzy_and_cross_supplier(
    migrated_db_url: str,
) -> None:
    engine = build_engine(migrated_db_url)
    SessionLocal = build_session_factory(engine)

    with SessionLocal() as db:
        sup_a = Supplier(name="Supplier Alpha", normalized_name="supplier alpha")
        sup_b = Supplier(name="Supplier Beta", normalized_name="supplier beta")
        prod_oil = Product(
            sku_code="OIL-1L",
            name="Fortune Sunflower Oil",
            pack_size_label="1 L",
            pack_value=Decimal("1"),
            pack_unit="l",
            canonical_unit_key="1000_ml",
            is_active=True,
        )
        prod_salt = Product(
            sku_code="SALT-1KG",
            name="Tata Salt",
            pack_size_label="1 kg",
            pack_value=Decimal("1"),
            pack_unit="kg",
            canonical_unit_key="1000_g",
            is_active=True,
        )
        prod_inactive = Product(
            sku_code="OLD-ITEM",
            name="Legacy Item",
            pack_size_label="1 pcs",
            pack_value=Decimal("1"),
            pack_unit="pcs",
            canonical_unit_key="1_pcs",
            is_active=False,
        )
        db.add_all([sup_a, sup_b, prod_oil, prod_salt, prod_inactive])
        db.flush()

        inv_a = Invoice(
            invoice_uid="mem-inv-a",
            source="web",
            image_path="mema.png",
            image_sha256="a" * 64,
            mime_type="image/png",
            file_size_bytes=100,
            status=InvoiceStatus.POSTED,
            supplier_id=sup_a.id,
        )
        inv_b = Invoice(
            invoice_uid="mem-inv-b",
            source="web",
            image_path="memb.png",
            image_sha256="b" * 64,
            mime_type="image/png",
            file_size_bytes=100,
            status=InvoiceStatus.POSTED,
            supplier_id=sup_b.id,
        )
        db.add_all([inv_a, inv_b])
        db.flush()

        # Supplier Alpha uses cryptic code "CODE-99" for Fortune Oil
        db.add(
            InvoiceLine(
                invoice_id=inv_a.id,
                line_number=1,
                raw_product_name="CODE-99",
                product_id=prod_oil.id,
                is_verified=True,
            )
        )
        # Supplier Beta uses the same cryptic code "CODE-99" for Tata Salt
        db.add(
            InvoiceLine(
                invoice_id=inv_b.id,
                line_number=1,
                raw_product_name="CODE-99",
                product_id=prod_salt.id,
                is_verified=True,
            )
        )
        # Inactive product mapping must be ignored
        db.add(
            InvoiceLine(
                invoice_id=inv_a.id,
                line_number=2,
                raw_product_name="DEAD-CODE",
                product_id=prod_inactive.id,
                is_verified=True,
            )
        )
        db.commit()

        active = [prod_oil, prod_salt]
        mem_a, global_a = build_sku_memory_lookup(
            db, supplier_id=sup_a.id, active_product_ids={p.id for p in active}
        )
        match_a = suggest_product_match(
            raw_name="CODE-99",
            raw_pack_size=None,
            products=active,
            supplier_memory=mem_a,
            global_memory=global_a,
        )
        assert match_a is not None
        assert match_a[0].id == prod_oil.id and match_a[1] == 100

        mem_b, global_b = build_sku_memory_lookup(
            db, supplier_id=sup_b.id, active_product_ids={p.id for p in active}
        )
        match_b = suggest_product_match(
            raw_name="CODE-99",
            raw_pack_size=None,
            products=active,
            supplier_memory=mem_b,
            global_memory=global_b,
        )
        assert match_b is not None
        assert match_b[0].id == prod_salt.id and match_b[1] == 100

        # Inactive product never suggested
        assert (
            suggest_product_match(
                raw_name="DEAD-CODE",
                raw_pack_size=None,
                products=active,
                supplier_memory=mem_a,
                global_memory=global_a,
            )
            is None
        )
    engine.dispose()
