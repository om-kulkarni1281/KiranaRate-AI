import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

function mockAuthenticatedApi(url: string) {
  if (url.endsWith("/api/v1/auth/status")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          needs_setup: false,
          authenticated: true,
          user: {
            id: 1,
            username: "ramesh_owner",
            email: "ramesh@kiranaiq.in",
            role: "ADMIN",
            is_active: true,
            created_at: "2026-12-01T00:00:00Z",
          },
          csrf_token: "csrf-test",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.endsWith("/health")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          status: "ok",
          app: "KiranaIQ V2",
          environment: "development",
          database: "connected",
          ai_provider: "mock",
          notification_provider: "mock",
          timestamp: "2026-12-01T00:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/dashboard/overview")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          lookback_days: 30,
          total_verified_purchases_paise: 0,
          total_verified_purchases_count: 0,
          total_invoices_processed: 0,
          pending_review_invoices: 0,
          posted_invoices_count: 0,
          active_suppliers_count: 0,
          tracked_products_count: 0,
          spend_trend: [],
          supplier_insights: [],
          meaningful_price_differences: [],
          disclaimer: "Historical rates only.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/purchases")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({ items: [], total: 0, total_net_amount_paise: 0 }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/intelligence/products")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          items: [],
          lookback_days: 90,
          min_gap_pct: 2,
          total_excluded_records: 0,
          disclaimer: "Historical rates only.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/products")) {
    return Promise.resolve(
      new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } }),
    );
  }
  if (url.includes("/api/v1/invoices")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          items: [],
          total: 0,
          status_counts: { ALL: 0, PENDING_REVIEW: 0, POSTED: 0, APPROVED: 0 },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/suppliers")) {
    return Promise.resolve(
      new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } }),
    );
  }
  if (url.includes("/api/v1/alerts")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          items: [],
          total: 0,
          status_counts: { OPEN: 0, ACKNOWLEDGED: 0, RESOLVED: 0, ALL: 0 },
          disclaimer: "All comparisons reflect verified historical purchase invoices only.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/notifications/logs")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          items: [],
          total: 0,
          status_counts: { PENDING: 0, SENT: 0, FAILED: 0, MOCK_SENT: 0, ALL: 0 },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/notifications/preferences")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          telegram_enabled: true,
          min_price_diff_pct: "2.00",
          min_price_diff_paise: 100,
          frequency: "IMMEDIATE",
          preferred_categories: [],
          quiet_hours_enabled: false,
          quiet_hours_start: "22:00",
          quiet_hours_end: "07:00",
          timezone_name: "Asia/Kolkata",
          max_alerts_per_day: 10,
          telegram_connected: false,
          telegram_username: null,
          telegram_chat_masked: null,
          telegram_linked_at: null,
          notification_provider: "mock",
          bot_token_configured: false,
          webhook_secret_configured: false,
          bot_username: "KiranaIQMockBot",
          available_categories: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  return Promise.resolve(new Response("{}", { status: 200 }));
}

describe("Phase 2 Production UI Foundation", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    window.localStorage.clear();
    window.history.pushState({}, "", "/");
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1440 });
    vi.spyOn(globalThis, "fetch").mockImplementation((input) =>
      mockAuthenticatedApi(String(input)),
    );
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    expect(errorSpy).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });

  it("navigates across all 8 production routes with clean layouts and zero preview mock values", async () => {
    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    });

    // Ensure zero preview mock figures leak into production Overview
    expect(screen.queryByText("₹2,84,650")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("₹0.00")).toBeInTheDocument();
    });

    const routeChecks: { link: string; heading: string }[] = [
      { link: "Invoices", heading: "Invoices" },
      { link: "Products", heading: "Products" },
      { link: "Suppliers", heading: "Suppliers" },
      { link: "Price Intelligence", heading: "Price Intelligence" },
      { link: "Purchase Ledger", heading: "Purchase Ledger" },
      { link: "Alerts", heading: "Alerts" },
      { link: "Settings", heading: "Settings" },
    ];

    for (const check of routeChecks) {
      await user.click(screen.getByRole("link", { name: check.link }));
      await waitFor(() => {
        expect(screen.getByRole("heading", { name: check.heading })).toBeInTheDocument();
      });
    }

    // Settings route verifies Account & Security and System Diagnostics (/health)
    await waitFor(() => {
      expect(screen.getAllByText("ramesh@kiranaiq.in")).toHaveLength(2);
    });
    await user.click(screen.getByRole("tab", { name: /System Diagnostics/i }));
    await waitFor(() => {
      expect(screen.getByText("connected")).toBeInTheDocument();
    });
  });

  it("supports sidebar collapse persistence, Ctrl+B shortcut, tooltips, and mobile drawer scroll-lock", async () => {
    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Collapse sidebar" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
    expect(window.localStorage.getItem("kiranaiq_v2_sidebar_collapsed")).toBe("true");
    expect(screen.getByRole("tooltip", { name: "Overview" })).toBeInTheDocument();

    // Ctrl+B toggles back to expanded on desktop
    await user.keyboard("{Control>}b{/Control}");
    expect(screen.getByRole("button", { name: "Collapse sidebar" })).toBeInTheDocument();

    // Mobile drawer opens, locks body scroll, and unlocks on close
    await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(document.body.style.overflow).toBe("hidden");

    await user.click(screen.getByRole("button", { name: "Close navigation menu" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(document.body.style.overflow).toBe("");
  });

  it("defaults sidebar to compact on tablet viewport width", async () => {
    window.innerWidth = 900;
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
    });
  });

  it("renders clean header without V2 badge, displays owner name initials, and opens account dropdown", async () => {
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : "";
      if (url.includes("/api/v1/auth/status")) {
        if (url.includes("/api/v1/auth/change-password")) {
        return Promise.resolve(
          new Response(JSON.stringify({ status: "password_changed", csrf_token: "csrf-next" }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
          new Response(
            JSON.stringify({
              needs_setup: false,
              authenticated: true,
              user: {
                id: 1,
                store_id: 1,
                store_name: "Om Kirana Mart",
                owner_name: "Om Kulkarni",
                username: "om_kirana",
                email: "om@kirana.in",
                role: "STORE_OWNER",
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-header",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("overview")) {
        if (url.includes("/api/v1/auth/change-password")) {
        return Promise.resolve(
          new Response(JSON.stringify({ status: "password_changed", csrf_token: "csrf-next" }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
          new Response(
            JSON.stringify({
              lookback_days: 30,
              total_verified_purchases_paise: 0,
              total_verified_purchases_count: 0,
              total_invoices_processed: 0,
              pending_review_invoices: 0,
              posted_invoices_count: 0,
              active_suppliers_count: 0,
              tracked_products_count: 0,
              spend_trend: [],
              supplier_insights: [],
              meaningful_price_differences: [],
              disclaimer: "Historical only.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/auth/change-password")) {
        return Promise.resolve(
          new Response(JSON.stringify({ status: "password_changed", csrf_token: "csrf-next" }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ items: [], total: 0, status_counts: { ALL: 0 } }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Account menu" })).toBeInTheDocument();
    });

    expect(screen.queryByText("V2")).not.toBeInTheDocument();
    expect(screen.queryByText(/Signed in as/i)).not.toBeInTheDocument();
    expect(screen.queryByText("om_kirana")).not.toBeInTheDocument();
    const header = screen.getByRole("banner");
    expect(header).toHaveTextContent("Overview");
    expect(header).not.toHaveTextContent("Om Kirana Mart");
    expect(screen.getByText("Om Kulkarni")).toBeInTheDocument();
    expect(screen.getAllByText("OK").length).toBeGreaterThanOrEqual(1);

    await user.click(screen.getByRole("button", { name: "Account menu" }));
    expect(screen.getByRole("menu", { name: "User account options" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Profile & Settings/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Change Password/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Sign Out/i })).toBeInTheDocument();

    await user.click(screen.getByRole("menuitem", { name: /Change Password/i }));
    expect(screen.getByRole("dialog", { name: "Change Password" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Current Password"), "OldPass123");
    await user.type(screen.getByLabelText("New Password"), "NewPass123");
    await user.type(screen.getByLabelText("Confirm New Password"), "NewPass123");
    await user.click(screen.getByRole("button", { name: "Update Password" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Change Password" })).not.toBeInTheDocument();
    });
  });
});
