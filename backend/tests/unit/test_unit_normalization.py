"""Unit tests for strict unit normalization, pack conversion, and incompatible-unit rules."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.models import Product
from app.services.unit_normalization import (
    IncompatibleUnitError,
    build_canonical_unit_key,
    compute_standard_base_rate,
    normalize_purchase_for_product,
)


def _make_product(pack_value: str, pack_unit: str, sku: str = "SKU-1") -> Product:
    pv = Decimal(pack_value)
    return Product(
        id=1,
        sku_code=sku,
        name="Test Product",
        pack_size_label=f"{pack_value}{pack_unit}",
        pack_value=pv,
        pack_unit=pack_unit,
        canonical_unit_key=build_canonical_unit_key(pv, pack_unit),
        is_active=True,
    )


def test_canonical_unit_key_generation() -> None:
    assert build_canonical_unit_key(Decimal("1"), "kg") == "1000_g"
    assert build_canonical_unit_key(Decimal("500"), "gm") == "500_g"
    assert build_canonical_unit_key(Decimal("1.5"), "ltr") == "1500_ml"
    assert build_canonical_unit_key(Decimal("1"), "dozen") == "12_piece"
    assert build_canonical_unit_key(Decimal("1"), "pack") == "1_pack"


def test_mass_and_volume_pack_conversions() -> None:
    # 500g pack product billed as 2 kg -> 4 canonical packs of 500g
    sugar_500g = _make_product("500", "g")
    res = normalize_purchase_for_product(
        product=sugar_500g,
        verified_quantity=Decimal("2"),
        verified_unit="kgs",
        net_amount_paise=20000,  # ₹200 for 2 kg = ₹50 per 500g pack
    )
    assert res.is_comparable is True
    assert res.normalized_quantity == Decimal("4.000")
    assert res.normalized_unit_price_paise == 5000
    assert res.canonical_unit_key == "500_g"

    # 1 kg product billed as 500 g -> 0.500 packs of 1 kg
    atta_1kg = _make_product("1", "kg")
    res2 = normalize_purchase_for_product(
        product=atta_1kg,
        verified_quantity=Decimal("500"),
        verified_unit="g",
        net_amount_paise=2500,  # ₹25 for 500g -> ₹50 per 1kg
    )
    assert res2.is_comparable is True
    assert res2.normalized_quantity == Decimal("0.500")
    assert res2.normalized_unit_price_paise == 5000

    # 500 ml oil billed as 2.5 L -> 5 packs of 500 ml
    oil_500ml = _make_product("500", "ml")
    res3 = normalize_purchase_for_product(
        product=oil_500ml,
        verified_quantity=Decimal("2.5"),
        verified_unit="litre",
        net_amount_paise=35000,  # ₹350 -> ₹70 per 500ml
    )
    assert res3.is_comparable is True
    assert res3.normalized_quantity == Decimal("5.000")
    assert res3.normalized_unit_price_paise == 7000


def test_discrete_pack_and_ambiguous_container_handling() -> None:
    parle_100g = _make_product("100", "g")
    # Discrete wrapper unit ("pack") maps 1:1 to packaged SKU
    ok = normalize_purchase_for_product(
        product=parle_100g,
        verified_quantity=Decimal("20"),
        verified_unit="PACK",
        net_amount_paise=92000,
    )
    assert ok.is_comparable is True
    assert ok.normalized_quantity == Decimal("20.000")
    assert ok.normalized_unit_price_paise == 4600

    # Ambiguous bulk container ("carton") must NOT invent pack counts -> excluded cleanly
    excluded = normalize_purchase_for_product(
        product=parle_100g,
        verified_quantity=Decimal("2"),
        verified_unit="carton",
        net_amount_paise=48000,
    )
    assert excluded.is_comparable is False
    assert excluded.exclusion_reason is not None
    assert "carton" in excluded.exclusion_reason.lower()


def test_incompatible_physical_dimensions_raise_error() -> None:
    oil_1l = _make_product("1", "l")
    with pytest.raises(IncompatibleUnitError, match="Incompatible units"):
        normalize_purchase_for_product(
            product=oil_1l,
            verified_quantity=Decimal("5"),
            verified_unit="kg",
            net_amount_paise=50000,
        )


def test_standard_base_rate_comparison_1kg_vs_500g() -> None:
    # 500g at ₹50.00 -> ₹100.00 per 1 kg
    rate_from_500g, label_500g = compute_standard_base_rate("500_g", 5000)
    assert rate_from_500g == 10000
    assert label_500g == "1 kg"

    # 1kg at ₹95.00 -> ₹95.00 per 1 kg
    rate_from_1kg, label_1kg = compute_standard_base_rate("1000_g", 9500)
    assert rate_from_1kg == 9500
    assert label_1kg == "1 kg"

    # Discrete pack -> None (no invented weight/volume rate)
    assert compute_standard_base_rate("1_pack", 2500) == (None, None)
