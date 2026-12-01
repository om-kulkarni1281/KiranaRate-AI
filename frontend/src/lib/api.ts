import type { AuthStatus, HealthResponse, User } from "@/types/auth";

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
