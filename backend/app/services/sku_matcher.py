"""Lightweight SKU normalization and fuzzy product suggestion utilities."""

from __future__ import annotations

import difflib
import re
from decimal import Decimal
from typing import Dict, Iterable, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceLine, InvoiceStatus, Product
from app.services.unit_normalization import (
    _UNIT_ALIASES,
    build_canonical_unit_key,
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
