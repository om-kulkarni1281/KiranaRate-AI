"""Lightweight SKU normalization and fuzzy product suggestion utilities."""

from __future__ import annotations

import difflib
import re
from decimal import Decimal
from typing import Iterable, Optional, Tuple

from app.models import Product

_UNIT_ALIASES = {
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
    "millilitre": "ml",
    "pc": "pack",
    "pcs": "pack",
    "pkt": "pack",
    "pkts": "pack",
    "pck": "pack",
    "packet": "pack",
    "packets": "pack",
    "pch": "pouch",
    "pouches": "pouch",
    "bags": "bag",
    "boxes": "box",
}


def normalize_unit_token(unit: str) -> str:
    clean = re.sub(r"[^a-z0-9]", "", (unit or "").strip().lower())
    return _UNIT_ALIASES.get(clean, clean or "unit")


def normalize_supplier_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def build_canonical_unit_key(pack_value: Decimal, pack_unit: str) -> str:
    """Build deterministic unit key (converting kg->g and l->ml so equivalent units align)."""
    unit = normalize_unit_token(pack_unit)
    val = Decimal(pack_value)
    if unit == "kg":
        val = val * Decimal("1000")
        unit = "g"
    elif unit == "l":
        val = val * Decimal("1000")
        unit = "ml"

    normalized_val = val.normalize()
    val_str = format(normalized_val, "f").rstrip("0").rstrip(".") if "." in format(normalized_val, "f") else format(normalized_val, "f")
    return f"{val_str}_{unit}"


def _clean_tokens(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    words = [normalize_unit_token(w) if w in _UNIT_ALIASES else w for w in cleaned.split()]
    return " ".join(words)


def suggest_product_match(
    *,
    raw_name: str,
    raw_pack_size: Optional[str],
    products: Iterable[Product],
    min_confidence: int = 65,
) -> Optional[Tuple[Product, int]]:
    """Suggest best active catalog SKU using standard-library token & sequence matching."""
    query_text = _clean_tokens(f"{raw_name} {raw_pack_size or ''}")
    if not query_text:
        return None
    query_tokens = set(query_text.split())

    best_product: Optional[Product] = None
    best_score = 0

    for prod in products:
        if not prod.is_active:
            continue
        candidate_text = _clean_tokens(f"{prod.brand or ''} {prod.name} {prod.pack_size_label}")
        candidate_tokens = set(candidate_text.split())
        if not candidate_tokens:
            continue

        seq_ratio = difflib.SequenceMatcher(None, query_text, candidate_text).ratio()
        overlap = len(query_tokens & candidate_tokens) / max(1, len(query_tokens | candidate_tokens))
        score = int(round((seq_ratio * 0.55 + overlap * 0.45) * 100))

        # Bonus if pack label appears verbatim
        if prod.pack_size_label and prod.pack_size_label.lower().replace(" ", "") in query_text.replace(" ", ""):
            score = min(99, score + 10)

        if score > best_score:
            best_score = score
            best_product = prod

    if best_product is not None and best_score >= min_confidence:
        return best_product, best_score
    return None
