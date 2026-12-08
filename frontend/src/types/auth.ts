export interface User {
  id: number;
  store_id?: number | null;
  store_name?: string | null;
  owner_name?: string | null;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface StaffMember {
  id: number;
  owner_name?: string | null;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthStatus {
  needs_setup: boolean;
  authenticated: boolean;
  allow_self_registration?: boolean;
  impersonating?: boolean;
  impersonated_store_name?: string | null;
  user: User | null;
  csrf_token: string;
}

export interface HealthResponse {
  status: string;
  app: string;
  environment: string;
  database: string;
  ai_provider: string;
  notification_provider: string;
  timestamp: string;
}

export interface SystemMetricsResponse {
  uptime_seconds: number;
  environment: string;
  ai_provider: string;
  notification_provider: string;
  sweep_enabled: boolean;
  api: {
    total_requests: number;
    error_5xx_count: number;
    avg_ms: number;
    p95_ms: number;
    max_ms: number;
  };
  ai: {
    calls_total: number;
    calls_succeeded: number;
    calls_failed: number;
    avg_latency_ms: number | null;
    last_latency_ms: number | null;
    last_error: string | null;
  };
  worker: {
    last_sweep_at: string | null;
    last_sweep_error: string | null;
  };
  database: {
    connected: boolean;
    db_size_bytes: number;
    wal_size_bytes: number;
  };
  storage: {
    invoice_files_count: number;
    invoice_storage_bytes: number;
    backup_files_count: number;
    backup_storage_bytes: number;
    latest_backup_at: string | null;
  };
  queues: {
    queued_invoices: number;
    scanning_invoices: number;
    scan_failed_invoices: number;
    pending_notifications: number;
    sent_notifications: number;
    failed_notifications: number;
  };
}
