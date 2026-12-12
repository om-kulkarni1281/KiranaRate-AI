"""Google Gemini Vision structured invoice extractor using google-genai SDK."""

from __future__ import annotations

import logging
import re
import traceback
from datetime import date
from decimal import Decimal
from typing import List, Optional

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

from app.providers.ai.base import ExtractionError
from app.schemas.invoices import ExtractedInvoiceData, ExtractedLineItemData

logger = logging.getLogger(__name__)
_SECRET_RE = re.compile(r"(AIza[0-9A-Za-z_-]{20,}|[?&]key=[^&\s]+)")


def _safe_exc_summary(exc: BaseException) -> str:
    return _SECRET_RE.sub("[redacted-key]", f"{type(exc).__name__}: {exc}")[:300]


class _GeminiTaxBreakdown(BaseModel):
    cgst: Optional[float] = None
    sgst: Optional[float] = None
    igst: Optional[float] = None
    cess: Optional[float] = None
    extra_charges: Optional[float] = None
    discount_total: Optional[float] = None
    round_off: Optional[float] = None


class _GeminiInvoiceSchema(BaseModel):
    """Gemini-compatible structured output schema without untyped map fields."""

    supplier_name: Optional[str] = Field(default=None, max_length=180)
    invoice_number: Optional[str] = Field(default=None, max_length=80)
    invoice_date: Optional[date] = Field(default=None)
    currency: str = Field(default="INR", max_length=8)
    subtotal: Optional[Decimal] = Field(default=None)
    tax_amount: Optional[Decimal] = Field(default=None)
    total_amount: Optional[Decimal] = Field(default=None)
    tax_breakdown: Optional[_GeminiTaxBreakdown] = Field(default=None)
    lines: List[ExtractedLineItemData] = Field(default_factory=list)

_SYSTEM_PROMPT = """You are a precise retail accounting OCR assistant for Indian kirana store wholesale invoices.
Extract invoice header details and line items accurately into the required JSON schema.

Strict rules:
1. NEVER invent, guess, or fabricate missing values. If a field is illegible, cut off, or not printed on the receipt, output null.
2. Preserve raw product descriptions verbatim in `product_name` as printed on the bill.
3. Return `invoice_date` strictly in YYYY-MM-DD format only when unambiguous, otherwise null.
4. Keep currency as "INR" unless another currency is explicitly printed.
5. `line_number` must be sequential starting from 1.
6. Monetary numbers (`printed_rate`, `discount`, `line_total`, `subtotal`, `tax_amount`, `total_amount`) must be plain decimals without currency symbols.
7. Extract printed `line_total` for each row verbatim as printed (do not recompute or alter printed amounts). If the invoice summary includes extra/fixed/freight charges, invoice-level discount, or round-off, extract them into `tax_breakdown.extra_charges`, `tax_breakdown.discount_total`, and `tax_breakdown.round_off`."""


def _extract_retry_after_seconds(exc: errors.APIError) -> Optional[float]:
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None)
    if headers is None:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw is None:
        return None
    try:
        val = float(str(raw).strip())
        return val if val >= 0 else None
    except (TypeError, ValueError):
        return None


class GeminiInvoiceExtractor:
    """Live Gemini Flash extractor backed by the official google-genai SDK."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout_seconds: int = 30,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for live Gemini extraction.")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._client = genai.Client(
            api_key=api_key.strip(),
            http_options=types.HttpOptions(
                timeout=timeout_seconds * 1000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def extract(self, image_bytes: bytes, mime_type: str) -> ExtractedInvoiceData:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    "Extract all visible invoice header fields and product line items as structured JSON.",
                ],
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=_GeminiInvoiceSchema,
                    temperature=0.0,
                ),
            )
        except errors.APIError as exc:
            status_code = getattr(exc, "code", None)
            retryable = status_code in (408, 429, 500, 502, 503, 504) or status_code is None
            retry_after = _extract_retry_after_seconds(exc) if retryable else None
            msg = (
                f"Gemini upstream temporary error ({status_code or 'network'})."
                if retryable
                else f"Gemini API error ({status_code})."
            )
            logger.warning("Gemini APIError (status=%s, retryable=%s): %s", status_code, retryable, _safe_exc_summary(exc))
            raise ExtractionError(
                msg,
                retryable=retryable,
                retry_after_seconds=retry_after,
                status_code=status_code,
            ) from exc
        except errors.UnknownApiResponseError as exc:
            logger.warning("Gemini returned unreadable upstream response: %s", _safe_exc_summary(exc))
            raise ExtractionError(
                "Gemini upstream returned an unreadable response.",
                retryable=True,
            ) from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            logger.warning("Gemini API request timed out: %s", _safe_exc_summary(exc))
            raise ExtractionError("Gemini API request timed out.", retryable=True) from exc
        except (ConnectionError, httpx.HTTPError, OSError) as exc:
            logger.warning("Gemini API network error: %s", _safe_exc_summary(exc))
            raise ExtractionError(
                f"Gemini API network error ({type(exc).__name__}).",
                retryable=True,
            ) from exc
        except Exception as exc:
            scrubbed_tb = _SECRET_RE.sub("[redacted-key]", traceback.format_exc())
            logger.error(
                "Unexpected error invoking Gemini extractor: %s\n%s",
                _safe_exc_summary(exc),
                scrubbed_tb,
            )
            raise ExtractionError(
                f"Unexpected error invoking Gemini extractor ({type(exc).__name__}).",
                retryable=True,
            ) from exc

        try:
            raw_text = (getattr(response, "text", None) or "").strip()
        except ValueError as exc:
            logger.warning("Gemini response had no readable text: %s", _safe_exc_summary(exc))
            raise ExtractionError("Gemini returned an unreadable extraction response.", retryable=False) from exc
        if not raw_text:
            raise ExtractionError("Gemini returned an empty extraction response.", retryable=False)

        try:
            parsed = _GeminiInvoiceSchema.model_validate_json(raw_text)
            breakdown = None
            if parsed.tax_breakdown is not None:
                non_null = {k: v for k, v in parsed.tax_breakdown.model_dump().items() if v is not None}
                breakdown = non_null or None
            usage = getattr(response, "usage_metadata", None)
            in_tok = getattr(usage, "prompt_token_count", None) if usage is not None else None
            out_tok = getattr(usage, "candidates_token_count", None) if usage is not None else None
            return ExtractedInvoiceData(
                supplier_name=parsed.supplier_name,
                invoice_number=parsed.invoice_number,
                invoice_date=parsed.invoice_date,
                currency=parsed.currency,
                subtotal=parsed.subtotal,
                tax_amount=parsed.tax_amount,
                total_amount=parsed.total_amount,
                tax_breakdown=breakdown,
                lines=parsed.lines,
                ai_input_tokens=int(in_tok) if in_tok is not None else None,
                ai_output_tokens=int(out_tok) if out_tok is not None else None,
            )
        except Exception as exc:
            raise ExtractionError(
                "Gemini output failed structured schema validation.",
                retryable=False,
            ) from exc
