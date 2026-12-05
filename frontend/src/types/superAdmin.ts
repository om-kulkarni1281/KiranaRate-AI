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
