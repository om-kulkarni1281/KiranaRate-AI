import type { AuthStatus, HealthResponse, StaffMember, SystemMetricsResponse, User } from "@/types/auth";
import type {
  InvoiceDetail,
  InvoiceListResponse,
  InvoiceSummary,
  ProductQuick,
  ReviewUpdatePayload,
  SupplierQuick,
} from "@/types/invoices";
import type {
  AlertStatus,
  NotificationLogItem,
  NotificationLogListResponse,
  NotificationPreference,
  NotificationPreferenceUpdatePayload,
  PriceAlert,
  PriceAlertListResponse,
  TelegramLinkTokenResponse,
  TelegramVerifyUpdatesResponse,
  TestNotificationResponse,
} from "@/types/notifications";
import type {
  AccountSecurityActionResponse,
  AccountSecurityHistoryResponse,
  AuditLogListResponse,
  BackupIntelligenceResponse,
  CentralTelegramManagementResponse,
  CentralTelegramShopItem,
  CentralTelegramTestResponse,
  AdminAlertTestResponse,
  ObservabilityHistoryResponse,
  PlatformAccount,
  PlatformAccountListResponse,
  PlatformAiIntelligence,
  PlatformAnalytics,
  PlatformBusinessIntelligence,
  PlatformGovernanceConfig,
  PlatformGovernanceConfigUpdate,
  PlatformMonitoring,
  PlatformObservability,
  PlatformOnboardingResponse,
  PlatformOverview,
  RescanTriggerResponse,
  SecurityForensicsResponse,
  ShopDetail,
  ShopImpersonateResponse,
  ShopListResponse,
  ShopSubscriptionListResponse,
  ShopSubscriptionOut,
  SubscriptionPaymentCreatePayload,
  SubscriptionPaymentOut,
  ShopSummary,
} from "@/types/superAdmin";
import type {
  DashboardOverview,
  ProductManage,
  ProductPriceComparisonListResponse,
  ProductPriceIntelligenceDetail,
  PurchaseLedgerListResponse,
  SupplierDetail,
  SupplierManage,
  SupplierPurchaseOrdersResponse,
  UnmappedRawLine,
} from "@/types/procurement";

let currentCsrfToken = "";

export function setCsrfToken(token: string): void {
  currentCsrfToken = token;
}

export function getCsrfToken(): string {
  return currentCsrfToken;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");

async function apiFetch<T>(url: string, init: RequestInit = {}): Promise<T> {
  const targetUrl = API_BASE_URL && url.startsWith("/") ? `${API_BASE_URL}${url}` : url;
  const headers = new Headers(init.headers);
  const method = (init.method ?? "GET").toUpperCase();

  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET" && method !== "HEAD" && currentCsrfToken) {
    headers.set("X-CSRF-Token", currentCsrfToken);
  }

  const response = await fetch(targetUrl, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (typeof errBody?.detail === "string") {
        message = errBody.detail;
      }
    } catch {
      // Keep default status message when body is not JSON
    }
    throw new ApiError(response.status, message);
  }

  return (await response.json()) as T;
}

export const authApi = {
  getHealth: () => apiFetch<HealthResponse>("/health"),
  getSystemMetrics: () => apiFetch<SystemMetricsResponse>("/api/v1/system/metrics"),
  getStatus: async (): Promise<AuthStatus> => {
    const data = await apiFetch<AuthStatus>("/api/v1/auth/status");
    setCsrfToken(data.csrf_token);
    return data;
  },
  setupAdmin: (payload: {
    username: string;
    email: string;
    password: string;
    confirm_password: string;
  }) =>
    apiFetch<User>("/api/v1/auth/setup", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  register: (payload: {
    store_name: string;
    owner_name: string;
    email: string;
    username: string;
    password: string;
    confirm_password: string;
  }) =>
    apiFetch<User>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: async (payload: { identifier: string; password: string }): Promise<AuthStatus> => {
    const data = await apiFetch<AuthStatus>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setCsrfToken(data.csrf_token);
    return data;
  },
  forgotPassword: (payload: { email: string }) =>
    apiFetch<{ message: string; cooldown_seconds: number }>("/api/v1/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyResetOtp: (payload: { email: string; otp: string }) =>
    apiFetch<{ verified: boolean; reset_token: string }>("/api/v1/auth/verify-reset-otp", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resetPassword: (payload: {
    email: string;
    reset_token: string;
    new_password: string;
    confirm_password: string;
  }) =>
    apiFetch<{ status: string; message: string }>("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: async (): Promise<void> => {
    const res = await apiFetch<{ status: string; csrf_token: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
    setCsrfToken(res.csrf_token);
  },
  stopImpersonation: async (): Promise<AuthStatus> => {
    const data = await apiFetch<AuthStatus>("/api/v1/auth/stop-impersonation", {
      method: "POST",
    });
    setCsrfToken(data.csrf_token);
    return data;
  },
  changePassword: async (payload: {
    current_password: string;
    new_password: string;
    confirm_new_password: string;
  }): Promise<{ status: string; csrf_token: string }> => {
    const res = await apiFetch<{ status: string; csrf_token: string }>("/api/v1/auth/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setCsrfToken(res.csrf_token);
    return res;
  },
  updateProfile: (payload: {
    owner_name?: string;
    store_name?: string;
    email?: string;
    current_password?: string;
  }) =>
    apiFetch<User>("/api/v1/auth/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  logoutAll: async (): Promise<void> => {
    const res = await apiFetch<{ status: string; csrf_token: string }>("/api/v1/auth/logout-all", {
      method: "POST",
    });
    setCsrfToken(res.csrf_token);
  },
  listStaff: () => apiFetch<StaffMember[]>("/api/v1/auth/staff"),
  createStaff: (payload: {
    full_name: string;
    username: string;
    email: string;
    password: string;
    confirm_password: string;
  }) =>
    apiFetch<StaffMember>("/api/v1/auth/staff", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateStaffStatus: (staffId: number, is_active: boolean) =>
    apiFetch<StaffMember>(`/api/v1/auth/staff/${staffId}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active }),
    }),
};

export const invoicesApi = {
  list: (params: { status?: string; supplier_id?: number; search?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    if (params.supplier_id !== undefined) qs.set("supplier_id", String(params.supplier_id));
    if (params.search && params.search.trim()) qs.set("search", params.search.trim());
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<InvoiceListResponse>(`/api/v1/invoices${suffix}`);
  },
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<InvoiceSummary>("/api/v1/invoices/upload", {
      method: "POST",
      body: form,
    });
  },
  getDetail: (invoiceId: number) => apiFetch<InvoiceDetail>(`/api/v1/invoices/${invoiceId}`),
  imageUrl: (invoiceId: number) => `/api/v1/invoices/${invoiceId}/image`,
  rescan: (invoiceId: number) =>
    apiFetch<InvoiceSummary>(`/api/v1/invoices/${invoiceId}/rescan`, { method: "POST" }),
  saveDraft: (invoiceId: number, payload: ReviewUpdatePayload) =>
    apiFetch<InvoiceDetail>(`/api/v1/invoices/${invoiceId}/review`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  approve: (invoiceId: number, payload?: ReviewUpdatePayload) =>
    apiFetch<InvoiceDetail>(`/api/v1/invoices/${invoiceId}/approve`, {
      method: "POST",
      body: payload ? JSON.stringify(payload) : undefined,
    }),
  reject: (invoiceId: number, reason: string) =>
    apiFetch<InvoiceSummary>(`/api/v1/invoices/${invoiceId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  recordPayment: (
    invoiceId: number,
    payload: { paid_paise: number; due_date?: string; payment_note?: string },
  ) =>
    apiFetch<InvoiceSummary>(`/api/v1/invoices/${invoiceId}/payment`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export const catalogApi = {
  listProducts: (search?: string) => {
    const qs = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    return apiFetch<ProductQuick[]>(`/api/v1/products${qs}`);
  },
  listProductsManage: (params: { search?: string; category?: string; activeOnly?: boolean } = {}) => {
    const qs = new URLSearchParams();
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.category && params.category !== "ALL") qs.set("category", params.category);
    if (params.activeOnly !== undefined) qs.set("active_only", String(params.activeOnly));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<ProductManage[]>(`/api/v1/products${suffix}`);
  },
  createProduct: (payload: {
    sku_code?: string;
    name: string;
    brand?: string;
    category?: string;
    pack_size_label: string;
    pack_value: string;
    pack_unit: string;
  }) =>
    apiFetch<ProductManage>("/api/v1/products", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateProduct: (
    productId: number,
    payload: {
      sku_code?: string;
      name?: string;
      brand?: string;
      category?: string;
      pack_size_label?: string;
      pack_value?: string;
      pack_unit?: string;
      is_active?: boolean;
    },
  ) =>
    apiFetch<ProductManage>(`/api/v1/products/${productId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  listUnmappedLines: () => apiFetch<UnmappedRawLine[]>("/api/v1/products/unmapped-lines"),
  mapRawLines: (productId: number, lineIds: number[]) =>
    apiFetch<{ mapped_count: number }>(`/api/v1/products/${productId}/map-lines`, {
      method: "POST",
      body: JSON.stringify({ line_ids: lineIds }),
    }),
  listSuppliers: () => apiFetch<SupplierQuick[]>("/api/v1/suppliers"),
  listSuppliersManage: (params: { search?: string; activeOnly?: boolean } = {}) => {
    const qs = new URLSearchParams();
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.activeOnly !== undefined) qs.set("active_only", String(params.activeOnly));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<SupplierManage[]>(`/api/v1/suppliers${suffix}`);
  },
  getSupplierDetail: (supplierId: number) =>
    apiFetch<SupplierDetail>(`/api/v1/suppliers/${supplierId}`),
  createSupplier: (payload: {
    name: string;
    phone?: string;
    gstin?: string;
    credit_days?: number;
  }) =>
    apiFetch<SupplierManage>("/api/v1/suppliers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSupplier: (
    supplierId: number,
    payload: {
      name?: string;
      phone?: string;
      gstin?: string;
      credit_days?: number;
      is_active?: boolean;
    },
  ) =>
    apiFetch<SupplierManage>(`/api/v1/suppliers/${supplierId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};

export const ledgerApi = {
  getItcSummary: (monthYm?: string) => {
    const qs = monthYm ? `?month_ym=${encodeURIComponent(monthYm)}` : "";
    return apiFetch<{
      month_ym: string;
      invoice_count: number;
      taxable_paise: number;
      cgst_paise: number;
      sgst_paise: number;
      igst_paise: number;
      cess_paise: number;
      total_tax_paise: number;
      total_invoice_paise: number;
    }>(`/api/v1/purchases/itc-summary${qs}`);
  },
  listPurchases: (params: {
    productId?: number;
    supplierId?: number;
    search?: string;
    dateFrom?: string;
    dateTo?: string;
    comparableOnly?: boolean;
    sortBy?: string;
    sortDir?: string;
    limit?: number;
    offset?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.productId !== undefined) qs.set("product_id", String(params.productId));
    if (params.supplierId !== undefined) qs.set("supplier_id", String(params.supplierId));
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.dateFrom) qs.set("date_from", params.dateFrom);
    if (params.dateTo) qs.set("date_to", params.dateTo);
    if (params.comparableOnly) qs.set("comparable_only", "true");
    if (params.sortBy) qs.set("sort_by", params.sortBy);
    if (params.sortDir) qs.set("sort_dir", params.sortDir);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PurchaseLedgerListResponse>(`/api/v1/purchases${suffix}`);
  },
  exportCsvUrl: (params: {
    productId?: number;
    supplierId?: number;
    search?: string;
    dateFrom?: string;
    dateTo?: string;
    comparableOnly?: boolean;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.productId !== undefined) qs.set("product_id", String(params.productId));
    if (params.supplierId !== undefined) qs.set("supplier_id", String(params.supplierId));
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.dateFrom) qs.set("date_from", params.dateFrom);
    if (params.dateTo) qs.set("date_to", params.dateTo);
    if (params.comparableOnly) qs.set("comparable_only", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return `/api/v1/purchases/export/csv${suffix}`;
  },
  exportGstCsvUrl: (params: {
    supplierId?: number;
    search?: string;
    dateFrom?: string;
    dateTo?: string;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.supplierId !== undefined) qs.set("supplier_id", String(params.supplierId));
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.dateFrom) qs.set("date_from", params.dateFrom);
    if (params.dateTo) qs.set("date_to", params.dateTo);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return `/api/v1/purchases/export/gst.csv${suffix}`;
  },
  exportTallyXmlUrl: (params: {
    supplierId?: number;
    search?: string;
    dateFrom?: string;
    dateTo?: string;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.supplierId !== undefined) qs.set("supplier_id", String(params.supplierId));
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.dateFrom) qs.set("date_from", params.dateFrom);
    if (params.dateTo) qs.set("date_to", params.dateTo);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return `/api/v1/purchases/export/tally.xml${suffix}`;
  },
};

export const intelligenceApi = {
  listComparisons: (params: { lookbackDays?: number; minGapPct?: number; search?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.lookbackDays !== undefined) qs.set("lookback_days", String(params.lookbackDays));
    if (params.minGapPct !== undefined) qs.set("min_gap_pct", String(params.minGapPct));
    if (params.search?.trim()) qs.set("search", params.search.trim());
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<ProductPriceComparisonListResponse>(`/api/v1/intelligence/products${suffix}`);
  },
  getProductDetail: (productId: number, lookbackDays = 90) =>
    apiFetch<ProductPriceIntelligenceDetail>(
      `/api/v1/intelligence/products/${productId}?lookback_days=${lookbackDays}`,
    ),
  getOverview: (lookbackDays = 30) =>
    apiFetch<DashboardOverview>(`/api/v1/dashboard/overview?lookback_days=${lookbackDays}`),
  getUsage: () =>
    apiFetch<{
      store_id: number | null;
      plan_code: string;
      plan_name: string;
      status: string;
      invoices_used: number;
      monthly_invoice_limit: number | null;
      invoice_usage_pct: number | null;
      staff_used: number;
      max_staff_users: number | null;
      storage_used_mb: number;
      storage_limit_mb: number | null;
      warning_80_pct: boolean;
      warnings: string[];
    }>("/api/v1/dashboard/usage"),
  getForecast: (lookbackDays = 30, horizonDays = 30) =>
    apiFetch<{
      lookback_days: number;
      horizon_days: number;
      historical_spend_paise: number;
      daily_avg_paise: number;
      weekly_run_rate_paise: number;
      projected_spend_paise: number;
      top_categories: { category: string; spend_paise: number }[];
      restock_candidates: {
        product_id: number;
        sku_code: string;
        product_name: string;
        order_count: number;
        total_spend_paise: number;
        avg_cadence_days: number;
        last_purchase_date: string;
      }[];
      basis: string;
    }>(`/api/v1/intelligence/forecast?lookback_days=${lookbackDays}&horizon_days=${horizonDays}`),
  listPurchaseOrders: (params: { lookbackDays?: number; minGapPct?: number; search?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.lookbackDays !== undefined) qs.set("lookback_days", String(params.lookbackDays));
    if (params.minGapPct !== undefined) qs.set("min_gap_pct", String(params.minGapPct));
    if (params.search?.trim()) qs.set("search", params.search.trim());
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<SupplierPurchaseOrdersResponse>(`/api/v1/intelligence/purchase-orders${suffix}`);
  },
  getWeeklyDigest: () =>
    apiFetch<{
      period_start: string;
      period_end: string;
      total_spend_paise: number;
      pending_review_invoices: number;
      outstanding_khata_paise: number;
      overdue_khata_paise: number;
      historical_comparable_spread_paise: number;
      top_price_increases: Array<{
        product_name: string;
        supplier_name: string;
        delta_paise: number;
        delta_pct: number;
      }>;
      reorder_recommendations: Array<{
        product_id: number;
        product_name: string;
        suggested_quantity: number;
        unit: string;
        confidence: string;
        urgency: string;
        reasoning: string;
      }>;
      disclaimer: string;
    }>("/api/v1/intelligence/weekly-digest"),
  getKhataAging: () =>
    apiFetch<{
      as_of: string;
      total_outstanding_paise: number;
      overdue_paise: number;
      upcoming_7d_paise: number;
      aging_buckets: {
        current_0_7d_paise: number;
        days_8_15_paise: number;
        days_16_30_paise: number;
        over_30d_paise: number;
      };
    }>("/api/v1/suppliers/khata-aging"),
};

export const notificationsApi = {
  listAlerts: (params: { status?: string; limit?: number; offset?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PriceAlertListResponse>(`/api/v1/alerts${suffix}`);
  },
  updateAlertStatus: (alertId: number, status: AlertStatus) =>
    apiFetch<PriceAlert>(`/api/v1/alerts/${alertId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  listLogs: (params: { status?: string; limit?: number; offset?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<NotificationLogListResponse>(`/api/v1/notifications/logs${suffix}`);
  },
  retryLog: (logId: number) =>
    apiFetch<NotificationLogItem>(`/api/v1/notifications/logs/${logId}/retry`, {
      method: "POST",
    }),
  getPreferences: () =>
    apiFetch<NotificationPreference>("/api/v1/notifications/preferences"),
  updatePreferences: (payload: NotificationPreferenceUpdatePayload) =>
    apiFetch<NotificationPreference>("/api/v1/notifications/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  generateTelegramLinkToken: () =>
    apiFetch<TelegramLinkTokenResponse>("/api/v1/notifications/telegram/link-token", {
      method: "POST",
    }),
  verifyTelegramUpdates: () =>
    apiFetch<TelegramVerifyUpdatesResponse>("/api/v1/notifications/telegram/verify-updates", {
      method: "POST",
    }),
  unlinkTelegram: () =>
    apiFetch<NotificationPreference>("/api/v1/notifications/telegram/link", {
      method: "DELETE",
    }),
  deferTelegramOnboarding: () =>
    apiFetch<NotificationPreference>("/api/v1/notifications/telegram/onboarding/defer", {
      method: "POST",
    }),
  sendTest: () =>
    apiFetch<TestNotificationResponse>("/api/v1/notifications/test", {
      method: "POST",
    }),
};

export const superAdminApi = {
  getOverview: () => apiFetch<PlatformOverview>("/api/v1/super-admin/overview"),
  listShops: (params: { search?: string; status?: string; limit?: number; offset?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<ShopListResponse>(`/api/v1/super-admin/shops${suffix}`);
  },
  getShopDetail: (shopId: number) => apiFetch<ShopDetail>(`/api/v1/super-admin/shops/${shopId}`),
  updateShopStatus: (shopId: number, is_active: boolean) =>
    apiFetch<ShopSummary>(`/api/v1/super-admin/shops/${shopId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ is_active }),
    }),
  listAccounts: (
    params: { search?: string; role?: string; status?: string; limit?: number; offset?: number } = {},
  ) => {
    const qs = new URLSearchParams();
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.role && params.role !== "ALL") qs.set("role", params.role);
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PlatformAccountListResponse>(`/api/v1/super-admin/accounts${suffix}`);
  },
  updateAccountStatus: (userId: number, is_active: boolean) =>
    apiFetch<PlatformAccount>(`/api/v1/super-admin/accounts/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ is_active }),
    }),
  getMonitoring: () => apiFetch<PlatformMonitoring>("/api/v1/super-admin/monitoring"),
  listAuditLogs: (
    params: { event_type?: string; search?: string; limit?: number; offset?: number } = {},
  ) => {
    const qs = new URLSearchParams();
    if (params.event_type && params.event_type !== "ALL") qs.set("event_type", params.event_type);
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<AuditLogListResponse>(`/api/v1/super-admin/audit-logs${suffix}`);
  },
  getAnalytics: (params: { range?: string; start_date?: string; end_date?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.range) qs.set("range", params.range);
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<PlatformAnalytics>(`/api/v1/super-admin/analytics${suffix}`);
  },
  getBusinessIntelligence: () =>
    apiFetch<PlatformBusinessIntelligence>("/api/v1/super-admin/business-intelligence"),
  getObservability: () => apiFetch<PlatformObservability>("/api/v1/super-admin/observability"),
  getSecurityForensics: (
    params: {
      date_from?: string;
      date_to?: string;
      user_id?: number;
      store_id?: number;
      event_type?: string;
      severity?: string;
      outcome?: string;
      search?: string;
      limit?: number;
      offset?: number;
    } = {},
  ) => {
    const qs = new URLSearchParams();
    if (params.date_from) qs.set("date_from", params.date_from);
    if (params.date_to) qs.set("date_to", params.date_to);
    if (params.user_id !== undefined) qs.set("user_id", String(params.user_id));
    if (params.store_id !== undefined) qs.set("store_id", String(params.store_id));
    if (params.event_type && params.event_type !== "ALL") qs.set("event_type", params.event_type);
    if (params.severity && params.severity !== "ALL") qs.set("severity", params.severity);
    if (params.outcome && params.outcome !== "ALL") qs.set("outcome", params.outcome);
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<SecurityForensicsResponse>(`/api/v1/super-admin/security-forensics${suffix}`);
  },
  unlockAccount: (userId: number) =>
    apiFetch<AccountSecurityActionResponse>(`/api/v1/super-admin/accounts/${userId}/unlock`, {
      method: "POST",
    }),
  forceLogoutAccount: (userId: number) =>
    apiFetch<AccountSecurityActionResponse>(`/api/v1/super-admin/accounts/${userId}/force-logout`, {
      method: "POST",
    }),
  getAccountSecurityHistory: (userId: number) =>
    apiFetch<AccountSecurityHistoryResponse>(
      `/api/v1/super-admin/accounts/${userId}/security-history`,
    ),
  getGovernanceConfig: () => apiFetch<PlatformGovernanceConfig>("/api/v1/super-admin/governance/config"),
  updateGovernanceConfig: (payload: PlatformGovernanceConfigUpdate) =>
    apiFetch<PlatformGovernanceConfig>("/api/v1/super-admin/governance/config", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getAiIntelligence: () => apiFetch<PlatformAiIntelligence>("/api/v1/super-admin/ai-intelligence"),
  rescanFailedInvoice: (invoiceId: number) =>
    apiFetch<RescanTriggerResponse>(`/api/v1/super-admin/scans/${invoiceId}/rescan`, {
      method: "POST",
    }),
  rescanAllFailedInvoices: () =>
    apiFetch<RescanTriggerResponse>("/api/v1/super-admin/scans/rescan-failed", {
      method: "POST",
    }),
  getObservabilityHistory: (range: "24h" | "7d" | "30d" = "24h") =>
    apiFetch<ObservabilityHistoryResponse>(`/api/v1/super-admin/observability/history?range=${range}`),
  getBackupStatus: () => apiFetch<BackupIntelligenceResponse>("/api/v1/super-admin/backups/status"),
  runBackupNow: () =>
    apiFetch<BackupIntelligenceResponse>("/api/v1/super-admin/backups/run", {
      method: "POST",
    }),
  listSubscriptions: () =>
    apiFetch<ShopSubscriptionListResponse>("/api/v1/super-admin/subscriptions"),
  listSubscriptionPayments: () =>
    apiFetch<SubscriptionPaymentOut[]>("/api/v1/super-admin/subscriptions/payments"),
  recordSubscriptionPayment: (storeId: number, payload: SubscriptionPaymentCreatePayload) =>
    apiFetch<SubscriptionPaymentOut>(`/api/v1/super-admin/subscriptions/${storeId}/payments`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSubscription: (
    storeId: number,
    payload: {
      plan_code?: string;
      status?: string;
      custom_invoice_limit?: number;
      custom_staff_limit?: number;
      custom_storage_limit_mb?: number;
    },
  ) =>
    apiFetch<ShopSubscriptionOut>(`/api/v1/super-admin/subscriptions/${storeId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getOnboarding: () => apiFetch<PlatformOnboardingResponse>("/api/v1/super-admin/onboarding"),
  getTelegramStatus: () =>
    apiFetch<CentralTelegramManagementResponse>("/api/v1/super-admin/telegram"),
  toggleShopTelegram: (storeId: number, telegramEnabled: boolean) =>
    apiFetch<CentralTelegramShopItem>(`/api/v1/super-admin/telegram/shops/${storeId}`, {
      method: "PATCH",
      body: JSON.stringify({ telegram_enabled: telegramEnabled }),
    }),
  disconnectShopTelegram: (storeId: number) =>
    apiFetch<CentralTelegramShopItem>(`/api/v1/super-admin/telegram/shops/${storeId}/disconnect`, {
      method: "POST",
    }),
  testCentralTelegram: () =>
    apiFetch<CentralTelegramTestResponse>("/api/v1/super-admin/telegram/test", {
      method: "POST",
    }),
  testAdminAlert: () =>
    apiFetch<AdminAlertTestResponse>("/api/v1/super-admin/governance/test-admin-alert", {
      method: "POST",
    }),
  impersonateShop: (shopId: number) =>
    apiFetch<ShopImpersonateResponse>(`/api/v1/super-admin/shops/${shopId}/impersonate`, {
      method: "POST",
    }),
};
