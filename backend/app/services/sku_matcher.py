"""Lightweight SKU normalization and fuzzy product suggestion utilities."""

from __future__ import annotations

import difflib
import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Iterable, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceLine, InvoiceStatus, Product
from app.services.unit_normalization import (
    _AMBIGUOUS_BULK_UNITS,
    _UNIT_ALIASES,
    IncompatibleUnitError,
    build_canonical_unit_key,
    normalize_product_name,
    normalize_unit_token,
)


def normalize_supplier_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def normalize_raw_product_key(raw_name: str) -> str:
    return _clean_tokens(raw_name)


def _clean_tokens(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    words = [normalize_unit_token(w) if w in _UNIT_ALIASES else w for w in cleaned.split()]
    return " ".join(words)


def build_sku_memory_lookup(
    db: Session,
    *,
    supplier_id: Optional[int],
    active_product_ids: set[int],
    store_id: Optional[int] = None,
    limit: int = 500,
) -> Tuple[Dict[str, int], Dict[str, int]]:
    """Build (supplier_memory, global_memory) from recent verified purchases."""
    supplier_memory: Dict[str, int] = {}
    global_memory: Dict[str, int] = {}
    if not active_product_ids:
        return supplier_memory, global_memory

    stmt = (
        select(Invoice.supplier_id, InvoiceLine.raw_product_name, InvoiceLine.product_id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(
            Invoice.status == InvoiceStatus.POSTED,
            InvoiceLine.product_id.is_not(None),
        )
    )
    if store_id is not None:
        stmt = stmt.where(Invoice.store_id == store_id)
    rows = db.execute(stmt.order_by(InvoiceLine.id.desc()).limit(limit)).all()

    for pur_sup_id, raw_name, prod_id in rows:
        if prod_id not in active_product_ids or not raw_name:
            continue
        key = normalize_raw_product_key(raw_name)
        if not key:
            continue
        if supplier_id is not None and pur_sup_id == supplier_id and key not in supplier_memory:
            supplier_memory[key] = prod_id
        if key not in global_memory:
            global_memory[key] = prod_id

    return supplier_memory, global_memory


def suggest_product_match(
    *,
    raw_name: str,
    raw_pack_size: Optional[str],
    products: Iterable[Product],
    min_confidence: int = 65,
    supplier_memory: Optional[Dict[str, int]] = None,
    global_memory: Optional[Dict[str, int]] = None,
) -> Optional[Tuple[Product, int]]:
    """Suggest best active catalog SKU using supplier memory, global memory, then fuzzy match."""
    active_products = [p for p in products if p.is_active]
    product_by_id = {p.id: p for p in active_products}

    raw_key = normalize_raw_product_key(raw_name)
    if raw_key:
        if supplier_memory and raw_key in supplier_memory:
            mem_prod = product_by_id.get(supplier_memory[raw_key])
            if mem_prod is not None:
                return mem_prod, 100
        if global_memory and raw_key in global_memory:
            mem_prod = product_by_id.get(global_memory[raw_key])
            if mem_prod is not None:
                return mem_prod, 95

    query_text = _clean_tokens(f"{raw_name} {raw_pack_size or ''}")
    if not query_text:
        return None
    query_tokens = set(query_text.split())

    best_product: Optional[Product] = None
    best_score = 0

    for prod in active_products:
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


_GENERIC_UNCERTAIN_NAMES = {
    "item",
    "unknown",
    "misc",
    "miscellaneous",
    "goods",
    "product",
    "tax",
    "gst",
    "discount",
    "null",
    "n/a",
    "na",
}

_KNOWN_UNITS_RE = (
    r"(kg|kgs|kilogram|kilograms|kilo|g|gm|gms|gram|grams|"
    r"l|ltr|ltrs|liter|liters|litre|litres|ml|mls|milliliter|milliliters|"
    r"pc|pcs|piece|pieces|dozen|doz|pk|pkt|pkts|pack|packs|packet|packets|"
    r"pouch|pouches|bag|bags|bottle|bottles|btl|jar|jars|tin|tins|can|cans|unit|units)"
)
_MULTIPACK_PLUS_RE = re.compile(
    rf"(\d+(?:\.\d+)?)\s*\+\s*(\d+(?:\.\d+)?)\s*{_KNOWN_UNITS_RE}\b",
    re.IGNORECASE,
)
_MULTIPACK_X_RE = re.compile(
    rf"(\d+(?:\.\d+)?)\s*[xX*]\s*(\d+(?:\.\d+)?)\s*{_KNOWN_UNITS_RE}\b",
    re.IGNORECASE,
)
_SINGLE_PACK_RE = re.compile(
    rf"(\d+(?:\.\d+)?)\s*{_KNOWN_UNITS_RE}\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProposedSkuSuggestion:
    name: str
    brand: Optional[str]
    sku_code: str
    pack_size_label: str
    pack_value: Decimal
    pack_unit: str


def parse_pack_specification(
    *,
    raw_name: str,
    raw_pack_size: Optional[str],
    raw_unit: Optional[str],
) -> Optional[Tuple[str, Decimal, str]]:
    """
    Extract (pack_size_label, pack_value, pack_unit) from pack_size or product name.
    Handles multi-pack offers (e.g. `5+1 LTR` -> 6 l, `2 x 500g` -> 1000 g).
    Returns None if pack size and unit are missing or ambiguous bulk containers.
    """
    sources = [s.strip() for s in (raw_pack_size or "", raw_name or "") if s and s.strip()]
    for text in sources:
        m_plus = _MULTIPACK_PLUS_RE.search(text)
        if m_plus:
            v1 = Decimal(m_plus.group(1))
            v2 = Decimal(m_plus.group(2))
            unit = normalize_unit_token(m_plus.group(3))
            total_val = v1 + v2
            if total_val > 0 and unit and unit not in _AMBIGUOUS_BULK_UNITS:
                label = f"{m_plus.group(1)}+{m_plus.group(2)} {unit.upper() if len(unit) <= 3 else unit}"
                return label, total_val, unit

        m_mul = _MULTIPACK_X_RE.search(text)
        if m_mul:
            count = Decimal(m_mul.group(1))
            each = Decimal(m_mul.group(2))
            unit = normalize_unit_token(m_mul.group(3))
            total_val = count * each
            if total_val > 0 and unit and unit not in _AMBIGUOUS_BULK_UNITS:
                label = f"{m_mul.group(1)}x{m_mul.group(2)} {unit.upper() if len(unit) <= 3 else unit}"
                return label, total_val, unit

        m_single = _SINGLE_PACK_RE.search(text)
        if m_single:
            val = Decimal(m_single.group(1))
            unit = normalize_unit_token(m_single.group(2))
            if val > 0 and unit and unit not in _AMBIGUOUS_BULK_UNITS:
                label = f"{m_single.group(1)} {unit.upper() if len(unit) <= 3 else unit}"
                return label, val, unit

    # Conservative fallback: only use raw_unit when it is a concrete non-bulk unit
    unit_tok = normalize_unit_token(raw_unit or "")
    if unit_tok and unit_tok not in _AMBIGUOUS_BULK_UNITS:
        label = f"1 {unit_tok.upper() if len(unit_tok) <= 3 else unit_tok}"
        return label, Decimal("1"), unit_tok

    return None


def _build_deterministic_sku_code(name: str, pack_label: str, canonical_unit_key: str) -> str:
    tokens = re.sub(r"[^A-Z0-9]+", "-", f"{name} {pack_label}".upper()).strip("-")
    prefix = "-".join([t for t in tokens.split("-") if t][:3])[:22] or "SKU"
    digest = hashlib.sha1(f"{normalize_product_name(name)}|{canonical_unit_key}".encode("utf-8")).hexdigest()[:4].upper()
    return f"{prefix}-{digest}"


def _clean_display_name(raw_name: str) -> str:
    collapsed = re.sub(r"\s+", " ", (raw_name or "").strip())
    if not collapsed:
        return ""
    if collapsed.isupper() or collapsed.islower():
        return collapsed.title()
    return collapsed


def propose_new_sku_for_line(
    *,
    raw_name: str,
    raw_brand: Optional[str],
    raw_pack_size: Optional[str],
    raw_unit: Optional[str],
    active_products: Iterable[Product],
) -> Optional[ProposedSkuSuggestion]:
    """
    Deterministically build a proposed new SKU for an unmatched invoice line when
    the product identity and pack specification are clear and non-ambiguous.
    Returns None when manual clarification is required.
    """
    clean_name = _clean_display_name(raw_name)
    norm_name = normalize_product_name(clean_name)
    if not norm_name or len(norm_name) < 2 or norm_name in _GENERIC_UNCERTAIN_NAMES:
        return None
    if "?" in clean_name or "unknown" in norm_name:
        return None

    pack_spec = parse_pack_specification(
        raw_name=raw_name,
        raw_pack_size=raw_pack_size,
        raw_unit=raw_unit,
    )
    if pack_spec is None:
        return None
    pack_label, pack_value, pack_unit = pack_spec

    try:
        canonical_key = build_canonical_unit_key(pack_value, pack_unit)
    except IncompatibleUnitError:
        return None

    # Never propose a duplicate of an existing active product in this store
    for prod in active_products:
        if prod.is_active and prod.normalized_name == norm_name and prod.canonical_unit_key == canonical_key:
            return None

    # Flag borderline/ambiguous catalog near-matches (confidence 45..64) for manual review
    ambiguous_near = suggest_product_match(
        raw_name=raw_name,
        raw_pack_size=raw_pack_size,
        products=active_products,
        min_confidence=45,
    )
    if ambiguous_near is not None:
        return None

    clean_brand = (raw_brand or "").strip() or None
    sku_code = _build_deterministic_sku_code(clean_name, pack_label, canonical_key)
    return ProposedSkuSuggestion(
        name=clean_name[:180],
        brand=clean_brand[:100] if clean_brand else None,
        sku_code=sku_code,
        pack_size_label=pack_label[:64],
        pack_value=pack_value,
        pack_unit=pack_unit[:32],
    )
