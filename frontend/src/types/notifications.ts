export type AlertStatus = "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
export type NotificationStatus = "PENDING" | "SENT" | "FAILED" | "MOCK_SENT";
export type NotificationFrequency = "IMMEDIATE" | "HOURLY_DIGEST" | "DAILY_DIGEST";

export interface NotificationLogBrief {
  id: number;
  status: NotificationStatus;
  attempt_count: number;
  sent_at: string | null;
  error_message: string | null;
}

export interface PriceAlert {
  id: number;
  alert_type: string;
  product_id: number;
  product_name: string;
  sku_code: string;
  pack_size_label: string;
  category: string | null;
  canonical_unit_key: string;
  high_supplier_id: number;
  high_supplier_name: string;
  low_supplier_id: number;
  low_supplier_name: string;
  high_unit_price_paise: number;
  low_unit_price_paise: number;
  baseline_unit_price_paise: number | null;
  price_diff_paise: number;
  pct_diff: string;
  high_purchase_date: string;
  low_purchase_date: string;
  explanation: string;
  status: AlertStatus;
  created_at: string;
  latest_notification: NotificationLogBrief | null;
}

export interface PriceAlertListResponse {
  items: PriceAlert[];
  total: number;
  status_counts: Record<string, number>;
  disclaimer: string;
}

export interface NotificationLogItem {
  id: number;
  alert_id: number | null;
  event_type: string;
  channel: string;
  recipient_masked: string;
  status: NotificationStatus;
  attempt_count: number;
  max_attempts: number;
  next_retry_at: string | null;
  last_attempt_at: string | null;
  sent_at: string | null;
  external_message_id: string | null;
  payload_preview: string | null;
  error_message: string | null;
  created_at: string;
}

export interface NotificationLogListResponse {
  items: NotificationLogItem[];
  total: number;
  status_counts: Record<string, number>;
}

export interface NotificationPreference {
  telegram_enabled: boolean;
  min_price_diff_pct: string;
  min_price_diff_paise: number;
  frequency: NotificationFrequency;
  preferred_categories: string[];
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  timezone_name: string;
  max_alerts_per_day: number;
  telegram_connected: boolean;
  telegram_username: string | null;
  telegram_chat_masked: string | null;
  telegram_linked_at: string | null;
  notification_provider: string;
  bot_token_configured: boolean;
  webhook_secret_configured: boolean;
  bot_username: string | null;
  available_categories: string[];
  show_telegram_onboarding_modal?: boolean;
  telegram_onboarding_deferred?: boolean;
}

export interface NotificationPreferenceUpdatePayload {
  telegram_enabled: boolean;
  min_price_diff_pct: string;
  min_price_diff_paise: number;
  frequency: NotificationFrequency;
  preferred_categories: string[];
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  max_alerts_per_day: number;
}

export interface TelegramLinkTokenResponse {
  verification_token: string;
  start_command: string;
  expires_at: string;
  bot_username: string | null;
  deep_link_url?: string | null;
}

export interface TelegramVerifyUpdatesResponse {
  linked: boolean;
  telegram_username: string | null;
  telegram_chat_masked: string | null;
  message: string;
}

export interface TestNotificationResponse {
  log: NotificationLogItem;
  delivered: boolean;
  message: string;
}
