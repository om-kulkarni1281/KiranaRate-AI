export interface PlatformAuditItem {
  id: number;
  event_type: string;
  user_id: number | null;
  actor_username: string | null;
  store_id: number | null;
  shop_name: string | null;
  ip_address: string | null;
  detail_json: string | null;
  created_at: string;
}

export interface PlatformOverview {
  total_shops: number;
  active_shops: number;
  inactive_shops: number;
  total_shop_owners: number;
  total_staff: number;
  total_invoices: number;
  invoice_status_counts: Record<string, number>;
  total_products: number;
  total_suppliers: number;
  new_registrations_7d: number;
  new_registrations_30d: number;
  system_health: {
    database_connected: boolean;
    ai_provider: string;
    notification_provider: string;
    telegram_polling_enabled: boolean;
    last_sweep_at: string | null;
    last_sweep_error: string | null;
  };
  recent_activity: PlatformAuditItem[];
}

export interface ShopSummary {
  id: number;
  name: string;
  owner_name: string;
  owner_username: string | null;
  owner_email: string | null;
  is_active: boolean;
  invoice_count: number;
  posted_invoice_count: number;
  product_count: number;
  supplier_count: number;
  telegram_connected: boolean;
  created_at: string;
}

export interface ShopListResponse {
  items: ShopSummary[];
  total: number;
}

export interface ShopDetail extends ShopSummary {
  staff_count: number;
  invoice_status_counts: Record<string, number>;
  telegram_chat_masked: string | null;
  ai_total_tokens?: number;
  recent_events: PlatformAuditItem[];
}

export interface PlatformAccount {
  id: number;
  username: string;
  email: string;
  owner_name: string | null;
  role: string;
  is_active: boolean;
  store_id: number | null;
  shop_name: string | null;
  telegram_connected: boolean;
  created_at: string;
}

export interface PlatformAccountListResponse {
  items: PlatformAccount[];
  total: number;
}

export interface FailedScanItem {
  id: number;
  invoice_uid: string;
  store_id: number | null;
  shop_name: string | null;
  error_message: string | null;
  retry_count: number;
  updated_at: string;
}

export interface FailedNotificationItem {
  id: number;
  store_id: number | null;
  channel: string;
  error_message: string | null;
  retry_count: number;
  created_at: string;
}

export interface PlatformMonitoring {
  backend_status: string;
  database_connected: boolean;
  ai_provider: string;
  gemini_configured: boolean;
  gemini_model: string;
  notification_provider: string;
  telegram_configured: boolean;
  telegram_polling_enabled: boolean;
  whatsapp_enabled?: boolean;
  whatsapp_configured?: boolean;
  sweep_enabled: boolean;
  last_sweep_at: string | null;
  last_sweep_error: string | null;
  api_requests_total: number;
  api_errors_total: number;
  ai_calls_total: number;
  ai_failures_total: number;
  recent_failed_scans: FailedScanItem[];
  recent_failed_notifications: FailedNotificationItem[];
}

export interface AuditLogListResponse {
  items: PlatformAuditItem[];
  total: number;
}

// --- Module 1: Advanced Analytics ---

export interface AnalyticsDailyPoint {
  date: string;
  new_shops: number;
  invoices_total: number;
  invoices_succeeded: number;
  invoices_failed: number;
  invoices_pending: number;
}

export interface AnalyticsShopUsageItem {
  shop_id: number;
  shop_name: string;
  is_active: boolean;
  invoice_count: number;
  posted_count: number;
  failed_count: number;
  product_count: number;
}

export interface PlatformAnalytics {
  range_key: string;
  start_date: string;
  end_date: string;
  total_shops: number;
  active_shops: number;
  inactive_shops: number;
  total_shop_owners: number;
  total_staff: number;
  new_registrations_in_range: number;
  registrations_today: number;
  registrations_7d: number;
  registrations_30d: number;
  shop_growth_pct: number | null;
  total_invoices: number;
  invoices_in_range: number;
  successful_invoices_in_range: number;
  pending_invoices_in_range: number;
  failed_invoices_in_range: number;
  invoice_growth_pct: number | null;
  total_products: number;
  total_suppliers: number;
  invoice_status_distribution: Record<string, number>;
  daily_trends: AnalyticsDailyPoint[];
  shop_usage_comparison: AnalyticsShopUsageItem[];
}

// --- Module 2: Business Intelligence & Operations ---

export interface BiProductInsightItem {
  product_name: string;
  category: string | null;
  canonical_unit_key: string;
  shop_count: number;
  purchase_count: number;
  total_quantity: number;
  min_historical_rate_paise: number;
  avg_historical_rate_paise: number;
  max_historical_rate_paise: number;
  price_movement_pct: number | null;
}

export interface BiCategoryCountItem {
  category: string;
  sku_count: number;
  purchase_count: number;
}

export interface BiSupplierInsightItem {
  supplier_label: string;
  shop_count: number;
  purchase_count: number;
  invoice_count: number;
  avg_price_variation_pct: number | null;
}

export interface BiShopEngagementItem {
  shop_ref: string;
  is_active: boolean;
  invoices_recent_14d: number;
  invoices_prev_14d: number;
  total_invoices: number;
  posted_rate_pct: number;
  telegram_connected: boolean;
  trend: "GROWING" | "STEADY" | "DECLINING" | "INACTIVE";
}

export interface BiRecommendationItem {
  id: string;
  category: string;
  severity: "INFO" | "OPPORTUNITY" | "ATTENTION";
  title: string;
  summary: string;
  metric_context: string;
}

export interface PlatformBusinessIntelligence {
  privacy_note: string;
  price_disclaimer: string;
  top_products: BiProductInsightItem[];
  category_distribution: BiCategoryCountItem[];
  top_suppliers: BiSupplierInsightItem[];
  shop_engagement: BiShopEngagementItem[];
  onboarding_metrics: {
    total_shops: number;
    telegram_linked_shops: number;
    telegram_adoption_pct: number;
    total_invoice_lines: number;
    unmapped_invoice_lines: number;
  };
  recommendations: BiRecommendationItem[];
}

// --- Module 3: Advanced Observability ---

export interface EndpointMetricItem {
  endpoint: string;
  count: number;
  errors: number;
  avg_ms: number;
  max_ms: number;
}

export interface ObservabilityAlertItem {
  id: string;
  severity: "WARNING" | "CRITICAL";
  component: string;
  title: string;
  detail: string;
}

export interface PlatformObservability extends PlatformMonitoring {
  uptime_seconds: number;
  frontend_status: string;
  database_size_bytes: number;
  wal_size_bytes: number;
  backup_files_count: number;
  backup_total_bytes: number;
  latest_backup_at: string | null;
  api_4xx_total: number;
  api_avg_ms: number;
  api_p50_ms?: number;
  api_p95_ms: number;
  api_max_ms: number;
  slow_endpoints: EndpointMetricItem[];
  ai_calls_succeeded: number;
  ai_success_rate_pct: number | null;
  ai_avg_latency_ms: number | null;
  ai_last_latency_ms: number | null;
  ai_last_error: string | null;
  ai_error_categories: Record<string, number>;
  invoice_retry_total: number;
  telegram_polls_total: number;
  telegram_poll_failures: number;
  telegram_last_poll_at: string | null;
  telegram_last_poll_error: string | null;
  telegram_invoices_total: number;
  notifications_sent_total: number;
  notifications_failed_total: number;
  notifications_pending_total: number;
  worker_runs_total: number;
  worker_failures_total: number;
  worker_last_duration_ms: number | null;
  alerts: ObservabilityAlertItem[];
}

// --- Module 4: Security Forensics ---

export interface ForensicsAuditItem extends PlatformAuditItem {
  severity: "INFO" | "WARNING" | "CRITICAL";
  outcome: "SUCCESS" | "FAILURE" | "BLOCKED";
}

export interface LockedIdentifierItem {
  identifier: string;
  retry_after_seconds: number;
}

export interface SecurityForensicsResponse {
  summary_counts: Record<string, number>;
  active_lockouts: LockedIdentifierItem[];
  items: ForensicsAuditItem[];
  total: number;
}

export interface AccountSecurityActionResponse {
  user_id: number;
  username: string;
  is_active: boolean;
  session_version: number;
  lockout_cleared: boolean;
  message: string;
}

export interface AccountSecurityHistoryResponse {
  account: PlatformAccount;
  is_locked: boolean;
  lockout_retry_after_seconds: number;
  events: ForensicsAuditItem[];
}

// --- Module 5: Platform Governance ---

export interface PlatformFeatureFlags {
  telegram_intake_enabled: boolean;
  price_intelligence_enabled: boolean;
  gst_export_enabled: boolean;
  tally_export_enabled: boolean;
  ai_sku_suggestions_enabled: boolean;
}

export interface PlatformGovernanceConfig {
  maintenance_mode: boolean;
  maintenance_message: string;
  maintenance_eta?: string;
  admin_alerts_enabled?: boolean;
  admin_alert_telegram_chat_id?: string;
  allow_self_registration: boolean;
  max_upload_size_mb: number;
  default_alert_min_gap_pct: number;
  observability_api_error_rate_pct: number;
  observability_gemini_failure_threshold: number;
  observability_telegram_stale_minutes: number;
  feature_flags: PlatformFeatureFlags;
  subscription_readiness: {
    billing_integrated: boolean;
    status: string;
    supported_future_plans: Array<{
      code: string;
      label: string;
      monthly_invoice_cap: number | null;
    }>;
    note: string;
  };
}

export type PlatformGovernanceConfigUpdate = Partial<{
  maintenance_mode: boolean;
  maintenance_message: string;
  maintenance_eta: string;
  admin_alerts_enabled: boolean;
  admin_alert_telegram_chat_id: string;
  allow_self_registration: boolean;
  max_upload_size_mb: number;
  default_alert_min_gap_pct: number;
  observability_api_error_rate_pct: number;
  observability_gemini_failure_threshold: number;
  observability_telegram_stale_minutes: number;
  feature_flags: PlatformFeatureFlags;
}>;

// --- P1: AI Extraction Intelligence & One-Click Rescan ---

export interface AiFieldAccuracyItem {
  field: string;
  corrected_count: number;
  total_invoices: number;
  accuracy_pct: number;
}

export interface SupplierExtractionAccuracyItem {
  supplier_label: string;
  invoices_tracked: number;
  avg_accuracy_pct: number;
  avg_lines_per_invoice: number;
  most_corrected_field: string | null;
}

export interface PlatformAiIntelligence {
  invoices_tracked: number;
  overall_accuracy_pct: number | null;
  field_accuracy: AiFieldAccuracyItem[];
  supplier_accuracy: SupplierExtractionAccuracyItem[];
}

export interface RescanTriggerResponse {
  rescanned_ids: number[];
  queued_count: number;
  message: string;
}

// --- P2: Persistent Observability & Backup Intelligence ---

export interface ObservabilityHistoryPoint {
  bucket_ts: string;
  api_requests: number;
  api_4xx: number;
  api_5xx: number;
  api_p50_ms: number;
  api_p95_ms: number;
  ai_calls: number;
  ai_succeeded: number;
  ai_failed: number;
  telegram_polls: number;
  telegram_failures: number;
  worker_runs: number;
  worker_failures: number;
}

export interface ObservabilityHistoryResponse {
  range_key: string;
  points: ObservabilityHistoryPoint[];
  error_categories_total: Record<string, number>;
  has_persisted_data: boolean;
}

export interface BackupIntelligenceResponse {
  database_size_bytes: number;
  invoice_storage_files: number;
  invoice_storage_bytes: number;
  backup_files_count: number;
  backup_total_bytes: number;
  latest_backup_name: string | null;
  latest_backup_at: string | null;
  latest_backup_sha256: string | null;
  latest_backup_size_bytes?: number;
  integrity_status: string;
  integrity_detail: string;
  encryption_configured?: boolean;
  checksum_status?: string;
  offsite_status: string;
  offsite_encrypted: boolean;
  offsite_last_sync_at: string | null;
  offsite_latest_file: string | null;
  offsite_detail: string;
  worker_status?: string;
  worker_heartbeat_at?: string | null;
  last_failure_at?: string | null;
  last_failure_message?: string | null;
  last_restore_test_at?: string | null;
  last_restore_test_status?: string;
  last_restore_test_detail?: string | null;
}

// --- P3: SaaS Subscriptions, Quotas & Onboarding Intelligence ---

export interface SubscriptionPlanOut {
  code: string;
  name: string;
  monthly_invoice_limit: number | null;
  max_staff_users: number | null;
  storage_limit_mb: number | null;
  advanced_features_enabled: boolean;
}

export interface ShopSubscriptionOut {
  store_id: number;
  shop_name: string;
  is_shop_active: boolean;
  plan_code: string;
  plan_name: string;
  status: string;
  period_start_ym: string;
  invoices_used: number;
  monthly_invoice_limit: number | null;
  invoice_usage_pct: number | null;
  staff_used: number;
  max_staff_users: number | null;
  storage_used_mb: number;
  storage_limit_mb: number | null;
  warning_80_pct: boolean;
}

export interface ShopSubscriptionListResponse {
  plans: SubscriptionPlanOut[];
  items: ShopSubscriptionOut[];
}

export interface ShopOnboardingHealthOut {
  store_id: number;
  shop_name: string;
  registered_at: string;
  hours_to_first_upload: number | null;
  hours_to_first_posted: number | null;
  telegram_connected: boolean;
  product_count: number;
  invoice_count: number;
  last_activity_at: string | null;
  health_score: number;
  score_breakdown: string[];
}

export interface CentralTelegramShopItem {
  store_id: number;
  shop_name: string;
  owner_username: string | null;
  telegram_enabled: boolean;
  telegram_connected: boolean;
  telegram_username: string | null;
  telegram_chat_masked: string | null;
  telegram_linked_at: string | null;
}

export interface CentralTelegramManagementResponse {
  bot_configured: boolean;
  bot_username: string | null;
  polling_enabled: boolean;
  webhook_secret_configured: boolean;
  polls_total: number;
  poll_failures: number;
  last_poll_at: string | null;
  last_poll_error: string | null;
  last_message_sent_at: string | null;
  worker_last_run_at: string | null;
  total_linked_shops: number;
  disabled_shops_count: number;
  telegram_invoices_total: number;
  shops: CentralTelegramShopItem[];
}

export interface CentralTelegramTestResponse {
  ok: boolean;
  bot_username: string | null;
  detail: string;
}

export interface AdminAlertTestResponse {
  ok: boolean;
  detail: string;
}

export interface ShopImpersonateResponse {
  ok: boolean;
  store_id: number;
  store_name: string;
  expires_at: number;
}

export interface SubscriptionPaymentOut {
  id: number;
  store_id: number;
  shop_name: string;
  plan_code: string;
  amount_paise: number;
  payment_reference: string;
  gst_invoice_number: string | null;
  valid_until: string;
  notes: string | null;
  created_at: string;
}

export interface SubscriptionPaymentCreatePayload {
  plan_code: string;
  amount_paise: number;
  payment_reference: string;
  gst_invoice_number?: string;
  valid_until: string;
  notes?: string;
}

export interface PlatformOnboardingResponse {
  items: ShopOnboardingHealthOut[];
}
