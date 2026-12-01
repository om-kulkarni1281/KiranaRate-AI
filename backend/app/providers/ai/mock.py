"""Deterministic mock AI invoice extractor for offline development and testing."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from app.providers.ai.base import ExtractionError
from app.schemas.invoices import ExtractedInvoiceData, ExtractedLineItemData


class MockInvoiceExtractor:
    """In-memory deterministic invoice extractor with configurable responses."""

    def __init__(
        self,
        *,
        preset_result: Optional[ExtractedInvoiceData] = None,
        raise_error: Optional[ExtractionError] = None,
    ) -> None:
        self._preset_result = preset_result
        self._raise_error = raise_error

    def extract(self, image_bytes: bytes, mime_type: str) -> ExtractedInvoiceData:
        if self._raise_error is not None:
            raise self._raise_error
        if self._preset_result is not None:
            return self._preset_result

        return ExtractedInvoiceData(
            supplier_name="Shree Ganesh Agencies",
            invoice_number="SGA/26-27/1001",
            invoice_date=date(2026, 12, 1),
            currency="INR",
            subtotal=Decimal("2380.00"),
            tax_amount=None,
            total_amount=Decimal("2380.00"),
            tax_breakdown=None,
            lines=[
                ExtractedLineItemData(
                    line_number=1,
                    product_name="PARLE-G GOLD 100G PACK",
                    brand="Parle",
                    pack_size="100g",
                    quantity=Decimal("20"),
                    unit="PACK",
                    printed_rate=Decimal("46.00"),
                    discount=Decimal("0.00"),
                    line_total=Decimal("920.00"),
                ),
                ExtractedLineItemData(
                    line_number=2,
                    product_name="FORTUNE SUNLITE REF OIL 1L PCH",
                    brand="Fortune",
                    pack_size="1L",
                    quantity=Decimal("10"),
                    unit="POUCH",
                    printed_rate=Decimal("146.00"),
                    discount=None,  # Deliberately null when absent/uncertain on receipt
                    line_total=Decimal("1460.00"),
                ),
            ],
        )
