"""Pydantic schemas for AI extraction, invoice intake, review, and ledger posting."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.models import InvoiceStatus


# ---------------------------------------------------------------------------
# Structured AI Extraction DTOs (Never invent missing fields -> Optional/None)
# ---------------------------------------------------------------------------

class ExtractedLineItemData(BaseModel):
    line_number: int = Field(..., ge=1)
    product_name: str = Field(..., min_length=1, max_length=255)
    brand: Optional[str] = Field(default=None, max_length=120)
    pack_size: Optional[str] = Field(default=None, max_length=64)
    quantity: Optional[Decimal] = Field(default=None)
    unit: Optional[str] = Field(default=None, max_length=32)
    printed_rate: Optional[Decimal] = Field(default=None)
    discount: Optional[Decimal] = Field(default=None)
    line_total: Optional[Decimal] = Field(default=None)


class ExtractedInvoiceData(BaseModel):
    supplier_name: Optional[str] = Field(default=None, max_length=180)
    invoice_number: Optional[str] = Field(default=None, max_length=80)
    invoice_date: Optional[date] = Field(default=None)
    currency: str = Field(default="INR", max_length=8)
    subtotal: Optional[Decimal] = Field(default=None)
    tax_amount: Optional[Decimal] = Field(default=None)
    total_amount: Optional[Decimal] = Field(default=None)
    tax_breakdown: Optional[Dict[str, Any]] = Field(default=None)
    lines: List[ExtractedLineItemData] = Field(default_factory=list)
    ai_input_tokens: Optional[int] = Field(default=None)
    ai_output_tokens: Optional[int] = Field(default=None)


# ---------------------------------------------------------------------------
# API Response & Request DTOs
# ---------------------------------------------------------------------------

class ProposedSkuOut(BaseModel):
    name: str
    brand: Optional[str] = None
    sku_code: str
    pack_size_label: str
    pack_value: Decimal
    pack_unit: str


class ProposedSkuCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    brand: Optional[str] = Field(default=None, max_length=100)
    sku_code: Optional[str] = Field(default=None, max_length=64)
    pack_size_label: str = Field(..., min_length=1, max_length=64)
    pack_value: Decimal = Field(..., gt=0)
    pack_unit: str = Field(..., min_length=1, max_length=32)


class InvoiceLineOut(BaseModel):
    id: int
    line_number: int
    raw_product_name: str
    raw_brand: Optional[str]
    raw_pack_size: Optional[str]
    raw_quantity: Optional[Decimal]
    raw_unit: Optional[str]
    raw_rate_paise: Optional[int]
    raw_discount_paise: Optional[int]
    raw_line_total_paise: Optional[int]
    product_id: Optional[int]
    product_sku: Optional[str] = None
    product_name: Optional[str] = None
    product_canonical_unit_key: Optional[str] = None
    suggested_match_confidence: Optional[int] = None
    verified_quantity: Optional[Decimal]
    verified_unit: Optional[str]
    verified_line_total_paise: Optional[int]
    is_verified: bool
    historical_avg_rate_paise: Optional[int] = None
    rate_hike_pct: Optional[float] = None
    rate_hike_flag: bool = False
    match_status: Literal["EXISTING_MATCH", "NEW_SKU_SUGGESTED", "NEEDS_CLARIFICATION"] = "NEEDS_CLARIFICATION"
    proposed_sku: Optional[ProposedSkuOut] = None


class InvoiceSummaryOut(BaseModel):
    id: int
    invoice_uid: str
    source: str
    mime_type: str
    file_size_bytes: int
    status: InvoiceStatus
    supplier_id: Optional[int]
    supplier_name: Optional[str] = None
    extracted_supplier_name: Optional[str]
    invoice_number: Optional[str]
    invoice_date: Optional[date]
    currency: str
    total_paise: Optional[int]
    payment_status: str = "UNPAID"
    paid_paise: int = 0
    due_date: Optional[date] = None
    paid_at: Optional[datetime] = None
    payment_note: Optional[str] = None
    line_count: int
    retry_count: int
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime


class InvoiceDetailOut(InvoiceSummaryOut):
    subtotal_paise: Optional[int]
    tax_paise: Optional[int]
    tax_breakdown: Optional[Dict[str, Any]] = None
    reviewed_by: Optional[int]
    reviewed_at: Optional[datetime]
    rejection_reason: Optional[str]
    duplicate_posted_invoice_uid: Optional[str] = None
    lines: List[InvoiceLineOut] = Field(default_factory=list)


class InvoiceListResponse(BaseModel):
    items: List[InvoiceSummaryOut]
    total: int
    status_counts: Dict[str, int]


class ReviewLineUpdateIn(BaseModel):
    id: Optional[int] = None
    line_number: int = Field(..., ge=1)
    raw_product_name: Optional[str] = Field(default=None, max_length=255)
    product_id: Optional[int] = None
    verified_quantity: Optional[Decimal] = None
    verified_unit: Optional[str] = Field(default=None, max_length=32)
    verified_line_total_paise: Optional[int] = None
    is_verified: bool = False
    create_sku: Optional[ProposedSkuCreateIn] = None


class ReviewUpdateRequest(BaseModel):
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = Field(default=None, max_length=160)
    invoice_number: Optional[str] = Field(default=None, max_length=80)
    invoice_date: Optional[date] = None
    subtotal_paise: Optional[int] = Field(default=None, ge=0)
    tax_paise: Optional[int] = Field(default=None, ge=0)
    total_paise: Optional[int] = Field(default=None, ge=0)
    lines: List[ReviewLineUpdateIn] = Field(default_factory=list)


class RejectInvoiceRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class InvoicePaymentUpdateRequest(BaseModel):
    paid_paise: int = Field(..., ge=0)
    due_date: Optional[date] = None
    payment_note: Optional[str] = Field(default=None, max_length=200)


class ProductQuickOut(BaseModel):
    id: int
    sku_code: str
    name: str
    brand: Optional[str]
    pack_size_label: str
    pack_value: Decimal
    pack_unit: str
    canonical_unit_key: str
    is_active: bool

    model_config = {"from_attributes": True}


class ProductQuickCreate(BaseModel):
    sku_code: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(..., min_length=2, max_length=180)
    brand: Optional[str] = Field(default=None, max_length=100)
    pack_size_label: str = Field(..., min_length=1, max_length=64)
    pack_value: Decimal = Field(..., gt=0)
    pack_unit: str = Field(..., min_length=1, max_length=24)


class SupplierQuickOut(BaseModel):
    id: int
    name: str
    normalized_name: str
    phone: Optional[str]
    gstin: Optional[str]
    is_active: bool

    model_config = {"from_attributes": True}


class SupplierQuickCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=32)
    gstin: Optional[str] = Field(default=None, max_length=20)
    credit_days: int = Field(default=0, ge=0, le=365)
