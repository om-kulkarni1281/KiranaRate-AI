"""Abstract interface and shared utilities for AI invoice extraction."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Protocol

from app.schemas.invoices import ExtractedInvoiceData


class ExtractionError(Exception):
    """Raised when an AI provider fails to extract structured invoice data."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        retry_after_seconds: Optional[float] = None,
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.status_code = status_code


class InvoiceExtractor(Protocol):
    """Provider protocol for structured invoice OCR/extraction."""

    def extract(self, image_bytes: bytes, mime_type: str) -> ExtractedInvoiceData:
        """Analyze raw invoice image bytes and return structured extracted data."""
        ...


def decimal_to_paise(amount: Optional[Decimal]) -> Optional[int]:
    """Convert INR Decimal amount safely into integer paise (ROUND_HALF_UP)."""
    if amount is None:
        return None
    paise = (amount * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(paise)
