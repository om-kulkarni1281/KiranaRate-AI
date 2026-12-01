"""AI extraction provider exports and factory."""

from __future__ import annotations

from app.core.config import Settings
from app.providers.ai.base import ExtractionError, InvoiceExtractor, decimal_to_paise
from app.providers.ai.gemini import GeminiInvoiceExtractor
from app.providers.ai.mock import MockInvoiceExtractor


def build_invoice_extractor(settings: Settings) -> InvoiceExtractor:
    """Instantiate live Gemini or mock extractor from environment config."""
    if settings.ai_provider.lower() == "gemini" and settings.gemini_api_key.strip():
        return GeminiInvoiceExtractor(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.gemini_timeout_seconds,
        )
    return MockInvoiceExtractor()


__all__ = [
    "ExtractionError",
    "GeminiInvoiceExtractor",
    "InvoiceExtractor",
    "MockInvoiceExtractor",
    "build_invoice_extractor",
    "decimal_to_paise",
]
