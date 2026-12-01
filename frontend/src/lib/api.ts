import type { AuthStatus, HealthResponse, User } from "@/types/auth";
import type {
  InvoiceDetail,
  InvoiceListResponse,
  InvoiceSummary,
  ProductQuick,
  ReviewUpdatePayload,
  SupplierQuick,
} from "@/types/invoices";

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

async function apiFetch<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const method = (init.method ?? "GET").toUpperCase();

  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET" && method !== "HEAD" && currentCsrfToken) {
    headers.set("X-CSRF-Token", currentCsrfToken);
  }

  const response = await fetch(url, {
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
  login: async (payload: { identifier: string; password: string }): Promise<AuthStatus> => {
    const data = await apiFetch<AuthStatus>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setCsrfToken(data.csrf_token);
    return data;
  },
  logout: async (): Promise<void> => {
    const res = await apiFetch<{ status: string; csrf_token: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
    setCsrfToken(res.csrf_token);
  },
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
};

export const catalogApi = {
  listProducts: (search?: string) => {
    const qs = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    return apiFetch<ProductQuick[]>(`/api/v1/products${qs}`);
  },
  createProduct: (payload: {
    sku_code?: string;
    name: string;
    brand?: string;
    pack_size_label: string;
    pack_value: string;
    pack_unit: string;
  }) =>
    apiFetch<ProductQuick>("/api/v1/products", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listSuppliers: () => apiFetch<SupplierQuick[]>("/api/v1/suppliers"),
  createSupplier: (payload: { name: string; phone?: string; gstin?: string }) =>
    apiFetch<SupplierQuick>("/api/v1/suppliers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
