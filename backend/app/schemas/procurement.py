"""Pydantic schemas for Phase 4 Products, Suppliers, Purchase Ledger, and Price Intelligence."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Products & Raw Invoice Description Mapping
# ---------------------------------------------------------------------------

class ProductManageOut(BaseModel):
    id: int
    sku_code: str
    name: str
    brand: Optional[str]
    category: Optional[str]
    pack_size_label: str
    pack_value: Decimal
    pack_unit: str
    canonical_unit_key: str
    is_active: bool
    purchase_count: int = 0
    latest_unit_price_paise: Optional[int] = None
    mapped_raw_descriptions: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ProductCreateRequest(BaseModel):
    sku_code: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(..., min_length=2, max_length=180)
    brand: Optional[str] = Field(default=None, max_length=100)
    category: Optional[str] = Field(default=None, max_length=80)
    pack_size_label: str = Field(..., min_length=1, max_length=64)
    pack_value: Decimal = Field(..., gt=0)
    pack_unit: str = Field(..., min_length=1, max_length=24)


class ProductUpdateRequest(BaseModel):
    sku_code: Optional[str] = Field(default=None, min_length=2, max_length=64)
    name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    brand: Optional[str] = Field(default=None, max_length=100)
    category: Optional[str] = Field(default=None, max_length=80)
    pack_size_label: Optional[str] = Field(default=None, min_length=1, max_length=64)
    pack_value: Optional[Decimal] = Field(default=None, gt=0)
    pack_unit: Optional[str] = Field(default=None, min_length=1, max_length=24)
    is_active: Optional[bool] = None


class UnmappedRawLineOut(BaseModel):
    line_id: int
    invoice_id: int
    invoice_uid: str
    invoice_number: Optional[str]
    raw_product_name: str
    raw_pack_size: Optional[str]
    raw_quantity: Optional[Decimal]
    raw_unit: Optional[str]


class MapRawLinesRequest(BaseModel):
    line_ids: List[int] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Suppliers Management
# ---------------------------------------------------------------------------

class SupplierManageOut(BaseModel):
    id: int
    name: str
    normalized_name: str
    phone: Optional[str]
    gstin: Optional[str]
    credit_days: int = 0
    is_active: bool
    verified_invoices_count: int = 0
    verified_purchases_count: int = 0
    total_spend_paise: int = 0
    outstanding_paise: int = 0
    last_purchase_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime


class SupplierUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=32)
    gstin: Optional[str] = Field(default=None, max_length=20)
    credit_days: Optional[int] = Field(default=None, ge=0, le=365)
    is_active: Optional[bool] = None


class SupplierInvoiceBrief(BaseModel):
    id: int
    invoice_uid: str
    invoice_number: Optional[str]
    invoice_date: Optional[date]
    total_paise: Optional[int]
    status: str


class PurchaseLedgerItemOut(BaseModel):
    id: int
    invoice_id: int
    invoice_uid: str
    invoice_number: Optional[str]
    product_id: int
    product_sku: str
    product_name: str
    pack_size_label: str
    supplier_id: int
    supplier_name: str
    purchase_date: date
    quantity: Decimal
    unit: str
    normalized_quantity: Decimal
    net_amount_paise: int
    normalized_unit_price_paise: int
    canonical_unit_key: str
    standard_base_rate_paise: Optional[int] = None
    standard_base_unit_label: Optional[str] = None
    is_comparable: bool
    exclusion_reason: Optional[str] = None
    created_at: datetime


class SupplierDetailOut(SupplierManageOut):
    recent_invoices: List[SupplierInvoiceBrief] = Field(default_factory=list)
    recent_purchases: List[PurchaseLedgerItemOut] = Field(default_factory=list)


class PurchaseLedgerListResponse(BaseModel):
    items: List[PurchaseLedgerItemOut]
    total: int
    total_net_amount_paise: int


# ---------------------------------------------------------------------------
# Cross-Supplier Price Intelligence & Overview Dashboard
# ---------------------------------------------------------------------------

class SupplierRateSummary(BaseModel):
    supplier_id: int
    supplier_name: str
    latest_rate_paise: int
    best_rate_paise: int
    average_rate_paise: int
    purchase_count: int
    last_purchase_date: date
    total_normalized_quantity: Decimal


class PriceTrendPoint(BaseModel):
    purchase_date: date
    supplier_id: int
    supplier_name: str
    unit_price_paise: int
    invoice_number: Optional[str]


class ExcludedPurchaseInfo(BaseModel):
    purchase_id: int
    invoice_uid: str
    supplier_name: str
    purchase_date: date
    raw_quantity: Decimal
    raw_unit: str
    reason: str


class ProductPriceComparisonSummary(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    brand: Optional[str]
    category: Optional[str]
    pack_size_label: str
    canonical_unit_key: str
    standard_base_unit_label: Optional[str] = None
    supplier_count: int
    purchase_count: int
    excluded_count: int = 0
    latest_rate_paise: int
    latest_supplier_name: str
    latest_purchase_date: date
    best_historical_rate_paise: int
    best_supplier_name: str
    best_purchase_date: date
    best_standard_base_rate_paise: Optional[int] = None
    highest_historical_rate_paise: int
    highest_supplier_name: str
    average_historical_rate_paise: int
    price_diff_paise: int
    pct_diff: Decimal
    is_meaningful_gap: bool


class ProductPriceComparisonListResponse(BaseModel):
    items: List[ProductPriceComparisonSummary]
    lookback_days: int
    min_gap_pct: float
    total_excluded_records: int
    disclaimer: str


class ProductPriceIntelligenceDetail(BaseModel):
    summary: ProductPriceComparisonSummary
    suppliers: List[SupplierRateSummary]
    trend: List[PriceTrendPoint]
    excluded_purchases: List[ExcludedPurchaseInfo] = Field(default_factory=list)
    disclaimer: str


class SpendTrendPoint(BaseModel):
    date: date
    spend_paise: int
    purchase_count: int


class SupplierInsightOut(BaseModel):
    supplier_id: int
    supplier_name: str
    verified_invoices_count: int
    total_spend_paise: int
    best_rate_wins: int
    compared_products_count: int


class MeaningfulPriceDiffOut(BaseModel):
    product_id: int
    product_name: str
    pack_size_label: str
    high_supplier_name: str
    low_supplier_name: str
    high_rate_paise: int
    low_rate_paise: int
    price_diff_paise: int
    pct_diff: Decimal
    latest_purchase_date: date


class DashboardOverviewResponse(BaseModel):
    lookback_days: int
    total_verified_purchases_paise: int
    total_verified_purchases_count: int
    total_invoices_processed: int
    pending_review_invoices: int
    posted_invoices_count: int
    active_suppliers_count: int
    tracked_products_count: int
    spend_trend: List[SpendTrendPoint]
    supplier_insights: List[SupplierInsightOut]
    meaningful_price_differences: List[MeaningfulPriceDiffOut]
    disclaimer: str
