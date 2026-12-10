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
    ai_total_tokens: int = 0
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
    whatsapp_enabled: bool = False
    whatsapp_configured: bool = False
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


# --- Module 1: Advanced Analytics ---


class AnalyticsDailyPoint(BaseModel):
    date: str
    new_shops: int
    invoices_total: int
    invoices_succeeded: int
    invoices_failed: int
    invoices_pending: int


class AnalyticsShopUsageItem(BaseModel):
    shop_id: int
    shop_name: str
    is_active: bool
    invoice_count: int
    posted_count: int
    failed_count: int
    product_count: int


class PlatformAnalyticsResponse(BaseModel):
    range_key: str
    start_date: str
    end_date: str
    total_shops: int
    active_shops: int
    inactive_shops: int
    total_shop_owners: int
    total_staff: int
    new_registrations_in_range: int
    registrations_today: int
    registrations_7d: int
    registrations_30d: int
    shop_growth_pct: Optional[float] = None
    total_invoices: int
    invoices_in_range: int
    successful_invoices_in_range: int
    pending_invoices_in_range: int
    failed_invoices_in_range: int
    invoice_growth_pct: Optional[float] = None
    total_products: int
    total_suppliers: int
    invoice_status_distribution: Dict[str, int]
    daily_trends: List[AnalyticsDailyPoint] = Field(default_factory=list)
    shop_usage_comparison: List[AnalyticsShopUsageItem] = Field(default_factory=list)


# --- Module 2: Business Intelligence & Operations (Aggregated & Anonymized) ---


class BiProductInsightItem(BaseModel):
    product_name: str
    category: Optional[str] = None
    canonical_unit_key: str
    shop_count: int
    purchase_count: int
    total_quantity: float
    min_historical_rate_paise: int
    avg_historical_rate_paise: int
    max_historical_rate_paise: int
    price_movement_pct: Optional[float] = None


class BiCategoryCountItem(BaseModel):
    category: str
    sku_count: int
    purchase_count: int


class BiSupplierInsightItem(BaseModel):
    supplier_label: str
    shop_count: int
    purchase_count: int
    invoice_count: int
    avg_price_variation_pct: Optional[float] = None


class BiShopEngagementItem(BaseModel):
    shop_ref: str
    is_active: bool
    invoices_recent_14d: int
    invoices_prev_14d: int
    total_invoices: int
    posted_rate_pct: float
    telegram_connected: bool
    trend: str  # "GROWING" | "STEADY" | "DECLINING" | "INACTIVE"


class BiRecommendationItem(BaseModel):
    id: str
    category: str
    severity: str  # "INFO" | "OPPORTUNITY" | "ATTENTION"
    title: str
    summary: str
    metric_context: str


class PlatformBusinessIntelligenceResponse(BaseModel):
    privacy_note: str
    price_disclaimer: str
    top_products: List[BiProductInsightItem] = Field(default_factory=list)
    category_distribution: List[BiCategoryCountItem] = Field(default_factory=list)
    top_suppliers: List[BiSupplierInsightItem] = Field(default_factory=list)
    shop_engagement: List[BiShopEngagementItem] = Field(default_factory=list)
    onboarding_metrics: Dict[str, object]
    recommendations: List[BiRecommendationItem] = Field(default_factory=list)


# --- Module 3: Advanced Observability ---


class EndpointMetricItem(BaseModel):
    endpoint: str
    count: int
    errors: int
    avg_ms: float
    max_ms: float


class ObservabilityAlertItem(BaseModel):
    id: str
    severity: str  # "WARNING" | "CRITICAL"
    component: str
    title: str
    detail: str


class PlatformObservabilityResponse(PlatformMonitoringResponse):
    uptime_seconds: int
    frontend_status: str
    database_size_bytes: int
    wal_size_bytes: int
    backup_files_count: int
    backup_total_bytes: int
    latest_backup_at: Optional[str] = None
    api_4xx_total: int
    api_avg_ms: float
    api_p50_ms: float = 0.0
    api_p95_ms: float
    api_max_ms: float
    slow_endpoints: List[EndpointMetricItem] = Field(default_factory=list)
    ai_calls_succeeded: int
    ai_success_rate_pct: Optional[float] = None
    ai_avg_latency_ms: Optional[float] = None
    ai_last_latency_ms: Optional[float] = None
    ai_last_error: Optional[str] = None
    ai_error_categories: Dict[str, int] = Field(default_factory=dict)
    invoice_retry_total: int
    telegram_polls_total: int
    telegram_poll_failures: int
    telegram_last_poll_at: Optional[str] = None
    telegram_last_poll_error: Optional[str] = None
    telegram_invoices_total: int
    notifications_sent_total: int
    notifications_failed_total: int
    notifications_pending_total: int
    worker_runs_total: int
    worker_failures_total: int
    worker_last_duration_ms: Optional[float] = None
    alerts: List[ObservabilityAlertItem] = Field(default_factory=list)


# --- Module 4: Security Forensics ---


class ForensicsAuditItem(PlatformAuditItem):
    severity: str  # "INFO" | "WARNING" | "CRITICAL"
    outcome: str   # "SUCCESS" | "FAILURE" | "BLOCKED"


class LockedIdentifierItem(BaseModel):
    identifier: str
    retry_after_seconds: int


class SecurityForensicsResponse(BaseModel):
    summary_counts: Dict[str, int]
    active_lockouts: List[LockedIdentifierItem] = Field(default_factory=list)
    items: List[ForensicsAuditItem] = Field(default_factory=list)
    total: int


class AccountSecurityActionResponse(BaseModel):
    user_id: int
    username: str
    is_active: bool
    session_version: int
    lockout_cleared: bool
    message: str


class AccountSecurityHistoryResponse(BaseModel):
    account: PlatformAccountOut
    is_locked: bool
    lockout_retry_after_seconds: int
    events: List[ForensicsAuditItem] = Field(default_factory=list)


# --- Module 5: Platform Governance ---


class PlatformFeatureFlags(BaseModel):
    telegram_intake_enabled: bool = True
    price_intelligence_enabled: bool = True
    gst_export_enabled: bool = True
    tally_export_enabled: bool = True
    ai_sku_suggestions_enabled: bool = True


class PlatformGovernanceConfigOut(BaseModel):
    maintenance_mode: bool
    maintenance_message: str
    maintenance_eta: str = ""
    admin_alerts_enabled: bool = False
    admin_alert_telegram_chat_id: str = ""
    allow_self_registration: bool
    max_upload_size_mb: int
    default_alert_min_gap_pct: float
    observability_api_error_rate_pct: float
    observability_gemini_failure_threshold: int
    observability_telegram_stale_minutes: int
    feature_flags: PlatformFeatureFlags
    subscription_readiness: Dict[str, object]


class PlatformGovernanceConfigUpdateRequest(BaseModel):
    maintenance_mode: Optional[bool] = None
    maintenance_message: Optional[str] = Field(default=None, max_length=240)
    maintenance_eta: Optional[str] = Field(default=None, max_length=80)
    admin_alerts_enabled: Optional[bool] = None
    admin_alert_telegram_chat_id: Optional[str] = Field(default=None, max_length=64)
    allow_self_registration: Optional[bool] = None
    max_upload_size_mb: Optional[int] = Field(default=None, ge=1, le=20)
    default_alert_min_gap_pct: Optional[float] = Field(default=None, ge=0.5, le=50.0)
    observability_api_error_rate_pct: Optional[float] = Field(default=None, ge=0.5, le=50.0)
    observability_gemini_failure_threshold: Optional[int] = Field(default=None, ge=1, le=100)
    observability_telegram_stale_minutes: Optional[int] = Field(default=None, ge=2, le=1440)
    feature_flags: Optional[PlatformFeatureFlags] = None


# --- P1: AI Extraction Intelligence & One-Click Rescan ---


class AiFieldAccuracyOut(BaseModel):
    field: str
    corrected_count: int
    total_invoices: int
    accuracy_pct: float


class SupplierExtractionAccuracyOut(BaseModel):
    supplier_label: str
    invoices_tracked: int
    avg_accuracy_pct: float
    avg_lines_per_invoice: float
    most_corrected_field: Optional[str] = None


class PlatformAiIntelligenceResponse(BaseModel):
    invoices_tracked: int
    overall_accuracy_pct: Optional[float] = None
    field_accuracy: List[AiFieldAccuracyOut] = Field(default_factory=list)
    supplier_accuracy: List[SupplierExtractionAccuracyOut] = Field(default_factory=list)


class RescanTriggerResponse(BaseModel):
    rescanned_ids: List[int] = Field(default_factory=list)
    queued_count: int
    message: str


# --- P2: Persistent Observability & Backup Intelligence ---


class ObservabilityHistoryPoint(BaseModel):
    bucket_ts: str
    api_requests: int
    api_4xx: int
    api_5xx: int
    api_p50_ms: float
    api_p95_ms: float
    ai_calls: int
    ai_succeeded: int
    ai_failed: int
    telegram_polls: int
    telegram_failures: int
    worker_runs: int
    worker_failures: int


class ObservabilityHistoryResponse(BaseModel):
    range_key: str
    points: List[ObservabilityHistoryPoint] = Field(default_factory=list)
    error_categories_total: Dict[str, int] = Field(default_factory=dict)
    has_persisted_data: bool


class BackupIntelligenceResponse(BaseModel):
    database_size_bytes: int
    invoice_storage_files: int
    invoice_storage_bytes: int
    backup_files_count: int
    backup_total_bytes: int
    latest_backup_name: Optional[str] = None
    latest_backup_at: Optional[str] = None
    latest_backup_sha256: Optional[str] = None
    latest_backup_size_bytes: int = 0
    integrity_status: str
    integrity_detail: str
    encryption_configured: bool = False
    checksum_status: str = "UNAVAILABLE"
    offsite_status: str
    offsite_encrypted: bool
    offsite_last_sync_at: Optional[str] = None
    offsite_latest_file: Optional[str] = None
    offsite_detail: str
    worker_status: str = "UNAVAILABLE"
    worker_heartbeat_at: Optional[str] = None
    last_failure_at: Optional[str] = None
    last_failure_message: Optional[str] = None
    last_restore_test_at: Optional[str] = None
    last_restore_test_status: str = "NOT_RUN"
    last_restore_test_detail: Optional[str] = None


# --- P3: SaaS Subscriptions, Quotas & Onboarding Intelligence ---


class SubscriptionPlanOut(BaseModel):
    code: str
    name: str
    monthly_invoice_limit: Optional[int] = None
    max_staff_users: Optional[int] = None
    storage_limit_mb: Optional[int] = None
    advanced_features_enabled: bool


class ShopSubscriptionOut(BaseModel):
    store_id: int
    shop_name: str
    is_shop_active: bool
    plan_code: str
    plan_name: str
    status: str
    period_start_ym: str
    invoices_used: int
    monthly_invoice_limit: Optional[int] = None
    invoice_usage_pct: Optional[float] = None
    staff_used: int
    max_staff_users: Optional[int] = None
    storage_used_mb: float
    storage_limit_mb: Optional[int] = None
    warning_80_pct: bool


class ShopSubscriptionListResponse(BaseModel):
    plans: List[SubscriptionPlanOut] = Field(default_factory=list)
    items: List[ShopSubscriptionOut] = Field(default_factory=list)


class ShopSubscriptionUpdateRequest(BaseModel):
    plan_code: Optional[str] = Field(default=None, max_length=32)
    status: Optional[str] = Field(default=None, max_length=24)
    custom_invoice_limit: Optional[int] = Field(default=None, ge=1)
    custom_staff_limit: Optional[int] = Field(default=None, ge=0)
    custom_storage_limit_mb: Optional[int] = Field(default=None, ge=10)


class ShopOnboardingHealthOut(BaseModel):
    store_id: int
    shop_name: str
    registered_at: datetime
    hours_to_first_upload: Optional[float] = None
    hours_to_first_posted: Optional[float] = None
    telegram_connected: bool
    product_count: int
    invoice_count: int
    last_activity_at: Optional[datetime] = None
    health_score: int
    score_breakdown: List[str] = Field(default_factory=list)


class PlatformOnboardingResponse(BaseModel):
    items: List[ShopOnboardingHealthOut] = Field(default_factory=list)


class CentralTelegramShopItem(BaseModel):
    store_id: int
    shop_name: str
    owner_username: Optional[str] = None
    telegram_enabled: bool
    telegram_connected: bool
    telegram_username: Optional[str] = None
    telegram_chat_masked: Optional[str] = None
    telegram_linked_at: Optional[datetime] = None


class CentralTelegramManagementResponse(BaseModel):
    bot_configured: bool
    bot_username: Optional[str] = None
    polling_enabled: bool
    webhook_secret_configured: bool
    polls_total: int
    poll_failures: int
    last_poll_at: Optional[str] = None
    last_poll_error: Optional[str] = None
    last_message_sent_at: Optional[datetime] = None
    worker_last_run_at: Optional[str] = None
    total_linked_shops: int
    disabled_shops_count: int
    telegram_invoices_total: int
    shops: List[CentralTelegramShopItem] = Field(default_factory=list)


class ShopTelegramToggleRequest(BaseModel):
    telegram_enabled: bool


class CentralTelegramTestResponse(BaseModel):
    ok: bool
    bot_username: Optional[str] = None
    detail: str


class AdminAlertTestResponse(BaseModel):
    ok: bool
    detail: str


class ShopImpersonateResponse(BaseModel):
    ok: bool
    store_id: int
    store_name: str
    expires_at: int


class SubscriptionPaymentCreateRequest(BaseModel):
    plan_code: str = Field(..., min_length=2, max_length=32)
    amount_paise: int = Field(..., ge=0, le=500_000_000)
    payment_reference: str = Field(..., min_length=2, max_length=120)
    gst_invoice_number: Optional[str] = Field(default=None, max_length=64)
    valid_until: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    notes: Optional[str] = Field(default=None, max_length=240)


class SubscriptionPaymentOut(BaseModel):
    id: int
    store_id: int
    shop_name: str
    plan_code: str
    amount_paise: int
    payment_reference: str
    gst_invoice_number: Optional[str] = None
    valid_until: str
    notes: Optional[str] = None
    created_at: datetime
