"""Pydantic schemas for the isolated Super Admin Portal API."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class PlatformAuditItem(BaseModel):
    id: int
    event_type: str
    user_id: Optional[int] = None
    actor_username: Optional[str] = None
    store_id: Optional[int] = None
    shop_name: Optional[str] = None
    ip_address: Optional[str] = None
    detail_json: Optional[str] = None
    created_at: datetime


class PlatformOverviewResponse(BaseModel):
    total_shops: int
    active_shops: int
    inactive_shops: int
    total_shop_owners: int
    total_staff: int
    total_invoices: int
    invoice_status_counts: Dict[str, int]
    total_products: int
    total_suppliers: int
    new_registrations_7d: int
    new_registrations_30d: int
    system_health: Dict[str, object]
    recent_activity: List[PlatformAuditItem] = Field(default_factory=list)


class ShopSummaryOut(BaseModel):
    id: int
    name: str
    owner_name: str
    owner_username: Optional[str] = None
    owner_email: Optional[str] = None
    is_active: bool
    invoice_count: int
    posted_invoice_count: int
    product_count: int
    supplier_count: int
    telegram_connected: bool
    created_at: datetime


class ShopListResponse(BaseModel):
    items: List[ShopSummaryOut]
    total: int


class ShopDetailOut(ShopSummaryOut):
    staff_count: int
    invoice_status_counts: Dict[str, int]
    telegram_chat_masked: Optional[str] = None
    recent_events: List[PlatformAuditItem] = Field(default_factory=list)


class ShopStatusUpdateRequest(BaseModel):
    is_active: bool


class PlatformAccountOut(BaseModel):
    id: int
    username: str
    email: str
    owner_name: Optional[str] = None
    role: str
    is_active: bool
    store_id: Optional[int] = None
    shop_name: Optional[str] = None
    telegram_connected: bool
    created_at: datetime


class PlatformAccountListResponse(BaseModel):
    items: List[PlatformAccountOut]
    total: int


class AccountStatusUpdateRequest(BaseModel):
    is_active: bool


class FailedScanItem(BaseModel):
    id: int
    invoice_uid: str
    store_id: Optional[int] = None
    shop_name: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int
    updated_at: datetime


class FailedNotificationItem(BaseModel):
    id: int
    store_id: Optional[int] = None
    channel: str
    error_message: Optional[str] = None
    retry_count: int
    created_at: datetime


class PlatformMonitoringResponse(BaseModel):
    backend_status: str
    database_connected: bool
    ai_provider: str
    gemini_configured: bool
    gemini_model: str
    notification_provider: str
    telegram_configured: bool
    telegram_polling_enabled: bool
    sweep_enabled: bool
    last_sweep_at: Optional[str] = None
    last_sweep_error: Optional[str] = None
    api_requests_total: int
    api_errors_total: int
    ai_calls_total: int
    ai_failures_total: int
    recent_failed_scans: List[FailedScanItem] = Field(default_factory=list)
    recent_failed_notifications: List[FailedNotificationItem] = Field(default_factory=list)


class AuditLogListResponse(BaseModel):
    items: List[PlatformAuditItem]
    total: int
