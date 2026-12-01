"""Strict unit normalization and pack-size conversion service for KiranaIQ V2."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Tuple

from app.models import Product

_UNIT_ALIASES = {
    "mgs": "mg",
    "milligram": "mg",
    "milligrams": "mg",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "kilo": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "ltr": "l",
    "ltrs": "l",
    "liter": "l",
    "liters": "l",
    "litre": "l",
    "litres": "l",
    "mls": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "millilitre": "ml",
    "millilitres": "ml",
    "pc": "piece",
    "pcs": "piece",
    "pieces": "piece",
    "dz": "dozen",
    "doz": "dozen",
    "dozens": "dozen",
    "pk": "pack",
    "pck": "pack",
    "pkt": "pack",
    "pkts": "pack",
    "packs": "pack",
    "packet": "pack",
    "packets": "pack",
    "pch": "pouch",
    "pouches": "pouch",
    "bags": "bag",
    "bottles": "bottle",
    "btl": "bottle",
    "jars": "jar",
    "tins": "tin",
    "cans": "can",
    "units": "unit",
    "boxes": "box",
    "cartons": "carton",
    "ctn": "carton",
    "ctns": "carton",
    "cases": "case",
    "crates": "crate",
    "bundles": "bundle",
    "trays": "tray",
    "sacks": "sack",
}

_PHYSICAL_DIMENSIONS = {
    "mg": ("mass", Decimal("0.001"), "g"),
    "g": ("mass", Decimal("1"), "g"),
    "kg": ("mass", Decimal("1000"), "g"),
    "ml": ("volume", Decimal("1"), "ml"),
    "l": ("volume", Decimal("1000"), "ml"),
    "piece": ("count", Decimal("1"), "piece"),
    "dozen": ("count", Decimal("12"), "piece"),
}

_SINGLE_PACK_UNITS = {"pack", "pouch", "bag", "bottle", "jar", "tin", "can", "unit"}
_AMBIGUOUS_BULK_UNITS = {"box", "carton", "case", "crate", "bundle", "tray", "sack"}


class IncompatibleUnitError(ValueError):
    """Raised when a line item unit is physically incompatible with its product unit."""


@dataclass(frozen=True)
class NormalizedPurchaseResult:
    canonical_unit: str
    normalized_quantity: Decimal
    normalized_unit_price_paise: int
    canonical_unit_key: str
    is_comparable: bool
    exclusion_reason: Optional[str] = None


def normalize_unit_token(unit: str) -> str:
    clean = re.sub(r"[^a-z0-9]", "", (unit or "").strip().lower())
    return _UNIT_ALIASES.get(clean, clean or "")


def normalize_product_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def build_canonical_unit_key(pack_value: Decimal, pack_unit: str) -> str:
    """
    Build deterministic canonical unit key.
    Supported physical units convert to base units (`g`, `ml`, `piece`), e.g.:
      1 kg   -> 1000_g
      500 g  -> 500_g
      1 l    -> 1000_ml
      12 pcs -> 12_piece
    """
    unit = normalize_unit_token(pack_unit)
    if not unit:
        raise IncompatibleUnitError("Product pack_unit cannot be empty.")

    val = Decimal(pack_value)
    if val <= 0:
        raise IncompatibleUnitError("Product pack_value must be positive.")

    if unit in _PHYSICAL_DIMENSIONS:
        _dim, factor, base_unit = _PHYSICAL_DIMENSIONS[unit]
        val = val * factor
        unit = base_unit

    normalized_val = val.normalize()
    val_str = format(normalized_val, "f")
    if "." in val_str:
        val_str = val_str.rstrip("0").rstrip(".")
    return f"{val_str}_{unit}"


def normalize_purchase_for_product(
    *,
    product: Product,
    verified_quantity: Decimal,
    verified_unit: str,
    net_amount_paise: int,
) -> NormalizedPurchaseResult:
    """
    Safely normalize verified invoice quantity & line net amount to the product's
    canonical unit basis.

    - Raises IncompatibleUnitError when physical dimensions conflict (e.g., kg vs ml).
    - Excludes ambiguous bulk containers (carton/box/case) from automatic comparison
      when they differ from the product's canonical unit rather than guessing counts.
    """
    if verified_quantity <= 0:
        raise IncompatibleUnitError("Verified quantity must be positive.")
    if net_amount_paise < 0:
        raise IncompatibleUnitError("Net amount cannot be negative.")

    line_unit = normalize_unit_token(verified_unit)
    prod_unit = normalize_unit_token(product.pack_unit)

    if not line_unit:
        raise IncompatibleUnitError("Verified unit is required.")

    # Rule 1: Exact unit match (1 invoice unit == 1 product pack unit)
    if line_unit == prod_unit:
        norm_qty = Decimal(verified_quantity).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        unit_price = int((Decimal(net_amount_paise) / norm_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return NormalizedPurchaseResult(
            canonical_unit=line_unit,
            normalized_quantity=norm_qty,
            normalized_unit_price_paise=unit_price,
            canonical_unit_key=product.canonical_unit_key,
            is_comparable=True,
        )

    line_dim_info = _PHYSICAL_DIMENSIONS.get(line_unit)
    prod_dim_info = _PHYSICAL_DIMENSIONS.get(prod_unit)

    # Rule 2 & 3: Physical dimension conversion or strict incompatibility rejection
    if line_dim_info is not None and prod_dim_info is not None:
        line_dim, line_factor, _ = line_dim_info
        prod_dim, prod_factor, _ = prod_dim_info
        if line_dim != prod_dim:
            raise IncompatibleUnitError(
                f"Incompatible units: line unit '{line_unit}' ({line_dim}) cannot convert to "
                f"product unit '{prod_unit}' ({prod_dim})."
            )
        line_in_base = Decimal(verified_quantity) * line_factor
        prod_in_base = Decimal(product.pack_value) * prod_factor
        norm_qty = (line_in_base / prod_in_base).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        if norm_qty <= 0:
            raise IncompatibleUnitError("Converted normalized quantity is too small to post.")
        unit_price = int((Decimal(net_amount_paise) / norm_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return NormalizedPurchaseResult(
            canonical_unit=line_unit,
            normalized_quantity=norm_qty,
            normalized_unit_price_paise=unit_price,
            canonical_unit_key=product.canonical_unit_key,
            is_comparable=True,
        )

    # Rule 4: Single-item packaged wrapper (e.g. 20 PACK of a 100g packaged SKU)
    if line_unit in _SINGLE_PACK_UNITS and (
        prod_dim_info is not None or prod_unit in _SINGLE_PACK_UNITS
    ):
        norm_qty = Decimal(verified_quantity).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        unit_price = int((Decimal(net_amount_paise) / norm_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return NormalizedPurchaseResult(
            canonical_unit=line_unit,
            normalized_quantity=norm_qty,
            normalized_unit_price_paise=unit_price,
            canonical_unit_key=product.canonical_unit_key,
            is_comparable=True,
        )

    # Rule 5: Ambiguous bulk container or unknown unit -> preserve ledger row, exclude from comparison
    norm_qty = Decimal(verified_quantity).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    unit_price = int((Decimal(net_amount_paise) / norm_qty).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    reason = (
        f"Ambiguous bulk container '{line_unit}' cannot be safely converted to '{product.canonical_unit_key}'."
        if line_unit in _AMBIGUOUS_BULK_UNITS
        else f"Unrecognized unit '{line_unit}' cannot be reliably converted to '{product.canonical_unit_key}'."
    )
    return NormalizedPurchaseResult(
        canonical_unit=line_unit,
        normalized_quantity=norm_qty,
        normalized_unit_price_paise=unit_price,
        canonical_unit_key=product.canonical_unit_key,
        is_comparable=False,
        exclusion_reason=reason,
    )


def compute_standard_base_rate(
    canonical_unit_key: str,
    unit_price_paise: int,
) -> Tuple[Optional[int], Optional[str]]:
    """
    Convert a pack price into an explicit standard base rate (`per 1 kg` or `per 1 L`)
    when the canonical unit key is mass (`g`) or volume (`ml`). Returns `(None, None)`
    for discrete pack/count items so no invalid assumptions are made.
    """
    if "_" not in (canonical_unit_key or ""):
        return None, None
    val_str, base_unit = canonical_unit_key.split("_", 1)
    try:
        pack_val = Decimal(val_str)
    except Exception:
        return None, None
    if pack_val <= 0:
        return None, None

    if base_unit == "g":
        per_kg = (Decimal(unit_price_paise) * Decimal("1000") / pack_val).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        return int(per_kg), "1 kg"
    if base_unit == "ml":
        per_l = (Decimal(unit_price_paise) * Decimal("1000") / pack_val).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        return int(per_l), "1 L"
    return None, None
