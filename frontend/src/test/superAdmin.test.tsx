import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

describe("Super Admin Portal Routing & Views", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    window.localStorage.clear();
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    expect(errorSpy).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });

  it("redirects non-super-admin users away from /super-admin", async () => {
    window.history.pushState({}, "", "/super-admin");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              needs_setup: false,
              authenticated: true,
              user: {
                id: 1,
                store_id: 1,
                store_name: "Om Kirana",
                username: "om_kirana",
                email: "om@kirana.in",
                role: "STORE_OWNER",
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-1",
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
              active_suppliers_count: 0,
              tracked_products_count: 0,
              spend_trend: [],
              supplier_insights: [],
              meaningful_price_differences: [],
              disclaimer: "Historical basis",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/intelligence/forecast")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              lookback_days: 30,
              horizon_days: 30,
              historical_spend_paise: 0,
              daily_avg_paise: 0,
              weekly_run_rate_paise: 0,
              projected_spend_paise: 0,
              top_categories: [],
              restock_candidates: [],
              basis: "Historical",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/invoices")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0, status_counts: {} }), { status: 200 }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.queryByText("Super Admin Console")).not.toBeInTheDocument();
      expect(screen.getAllByText("Om Kirana").length).toBeGreaterThan(0);
    });
  });

  it("renders Super Admin Overview and Shops Management with status toggle", async () => {
    window.history.pushState({}, "", "/super-admin");
    let shopActive = true;

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.endsWith("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              needs_setup: false,
              authenticated: true,
              user: {
                id: 99,
                store_id: null,
                owner_name: "Platform Owner",
                username: "platform_super",
                email: "super@kiranaiq.in",
                role: "SUPER_ADMIN",
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-sa",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/super-admin/overview")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_shops: 4,
              active_shops: 3,
              inactive_shops: 1,
              total_shop_owners: 4,
              total_staff: 2,
              total_invoices: 42,
              invoice_status_counts: { POSTED: 35, PENDING_REVIEW: 7 },
              total_products: 55,
              total_suppliers: 12,
              new_registrations_7d: 2,
              new_registrations_30d: 4,
              system_health: {
                database_connected: true,
                ai_provider: "gemini",
                notification_provider: "telegram",
                telegram_polling_enabled: true,
                last_sweep_at: null,
                last_sweep_error: null,
              },
              recent_activity: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/shops/7/status") && method === "PATCH") {
        shopActive = false;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 7,
              name: "Om Kirana",
              owner_name: "Om Kulkarni",
              owner_username: "om_kirana",
              owner_email: "om@kirana.in",
              is_active: false,
              invoice_count: 10,
              posted_invoice_count: 8,
              product_count: 15,
              supplier_count: 3,
              telegram_connected: true,
              created_at: "2026-12-01T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/shops")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: 7,
                  name: "Om Kirana",
                  owner_name: "Om Kulkarni",
                  owner_username: "om_kirana",
                  owner_email: "om@kirana.in",
                  is_active: shopActive,
                  invoice_count: 10,
                  posted_invoice_count: 8,
                  product_count: 15,
                  supplier_count: 3,
                  telegram_connected: true,
                  created_at: "2026-12-01T00:00:00Z",
                },
              ],
              total: 1,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Platform Overview")).toBeInTheDocument();
      expect(screen.getByText("42")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("link", { name: "Shops" }));
    await waitFor(() => {
      expect(screen.getByText("Om Kirana")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Deactivate" }));
    await user.click(screen.getByRole("button", { name: "Confirm Deactivate" }));

    await waitFor(() => {
      expect(screen.getByText(/deactivated/i)).toBeInTheDocument();
    });
  });

  it("renders Super Admin Command Center modules (Analytics, BI, Observability, Forensics, Governance)", async () => {
    window.history.pushState({}, "", "/super-admin/governance");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              needs_setup: false,
              authenticated: true,
              user: {
                id: 99,
                store_id: null,
                store_name: null,
                username: "super_owner",
                email: "sa@kiranaiq.in",
                role: "SUPER_ADMIN",
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-sa",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/governance/config")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              maintenance_mode: false,
              maintenance_message: "Scheduled maintenance",
              allow_self_registration: true,
              max_upload_size_mb: 5,
              default_alert_min_gap_pct: 2.0,
              observability_api_error_rate_pct: 5.0,
              observability_gemini_failure_threshold: 3,
              observability_telegram_stale_minutes: 15,
              feature_flags: {
                telegram_intake_enabled: true,
                price_intelligence_enabled: true,
                gst_export_enabled: true,
                tally_export_enabled: true,
                ai_sku_suggestions_enabled: true,
              },
              subscription_readiness: {
                billing_integrated: false,
                status: "ARCHITECTURE_READY",
                supported_future_plans: [
                  { code: "FREE_STARTER", label: "Starter", monthly_invoice_cap: 50 },
                ],
                note: "Architecture ready.",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/subscriptions")) {
        return Promise.resolve(
          new Response(JSON.stringify({ plans: [], items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.includes("/api/v1/super-admin/onboarding")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.includes("/api/v1/super-admin/subscriptions/payments")) {
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.includes("/api/v1/super-admin/observability/history")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              range_key: "24h",
              points: [],
              error_categories_total: {},
              has_persisted_data: false,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/telegram")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              bot_configured: true,
              bot_username: "KiranaIQ_Omkulkarni_bot",
              polling_enabled: true,
              webhook_secret_configured: true,
              polls_total: 12,
              poll_failures: 0,
              last_poll_at: "2026-12-07T08:00:00Z",
              last_poll_error: null,
              last_message_sent_at: "2026-12-07T08:00:00Z",
              worker_last_run_at: "2026-12-07T08:00:00Z",
              total_linked_shops: 1,
              disabled_shops_count: 0,
              telegram_invoices_total: 3,
              shops: [
                {
                  store_id: 1,
                  shop_name: "Alpha Kirana",
                  owner_username: "alpha_owner",
                  telegram_enabled: true,
                  telegram_connected: true,
                  telegram_username: "alpha_tg",
                  telegram_chat_masked: "****1001",
                  telegram_linked_at: "2026-12-07T08:00:00Z",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/backups/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              database_size_bytes: 1024,
              invoice_storage_files: 5,
              invoice_storage_bytes: 4096,
              backup_files_count: 1,
              backup_total_bytes: 2048,
              latest_backup_name: "kiranaiq_v2_20261207.db",
              latest_backup_at: "2026-12-07T08:00:00Z",
              latest_backup_sha256: "abc",
              integrity_status: "VERIFIED",
              integrity_detail: "ok",
              offsite_status: "VERIFIED",
              offsite_encrypted: true,
              offsite_last_sync_at: "2026-12-07T08:00:00Z",
              offsite_latest_file: "kiranaiq_v2_20261207.db.enc",
              offsite_detail: "ok",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/super-admin/observability")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              backend_status: "ok",
              database_connected: true,
              ai_provider: "gemini",
              gemini_configured: true,
              gemini_model: "gemini-2.5-flash",
              notification_provider: "telegram",
              telegram_configured: true,
              telegram_polling_enabled: true,
              sweep_enabled: true,
              last_sweep_at: null,
              last_sweep_error: null,
              api_requests_total: 100,
              api_errors_total: 0,
              ai_calls_total: 10,
              ai_failures_total: 0,
              recent_failed_scans: [],
              recent_failed_notifications: [],
              uptime_seconds: 60,
              frontend_status: "served",
              database_size_bytes: 1024,
              wal_size_bytes: 0,
              backup_files_count: 1,
              backup_total_bytes: 2048,
              latest_backup_at: null,
              api_4xx_total: 1,
              api_avg_ms: 12.5,
              api_p50_ms: 12.5,
              api_p95_ms: 25.0,
              api_max_ms: 30.0,
              slow_endpoints: [],
              ai_calls_succeeded: 10,
              ai_success_rate_pct: 100.0,
              ai_avg_latency_ms: 500.0,
              ai_last_latency_ms: 480.0,
              ai_last_error: null,
              ai_error_categories: {},
              invoice_retry_total: 0,
              telegram_polls_total: 5,
              telegram_poll_failures: 0,
              telegram_last_poll_at: null,
              telegram_last_poll_error: null,
              telegram_invoices_total: 2,
              notifications_sent_total: 4,
              notifications_failed_total: 0,
              notifications_pending_total: 0,
              worker_runs_total: 5,
              worker_failures_total: 0,
              worker_last_duration_ms: 15.0,
              alerts: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Platform Governance & Settings")).toBeInTheDocument();
      expect(screen.getByText("ARCHITECTURE_READY")).toBeInTheDocument();
    });

    // Verify top-right profile menu replaces raw "Signed in as" text
    expect(screen.queryByText(/Signed in as/i)).not.toBeInTheDocument();
    const profileBtn = screen.getByRole("button", { name: "Profile menu" });
    await user.click(profileBtn);
    const profileMenu = screen.getByRole("menu", { name: "Super Admin profile options" });
    expect(profileMenu).toBeInTheDocument();
    expect(within(profileMenu).getByText("sa@kiranaiq.in")).toBeInTheDocument();
    expect(within(profileMenu).getByText("Super Admin")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Platform Settings/i })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu", { name: "Super Admin profile options" })).not.toBeInTheDocument();

    // Verify collapsible sidebar toggle works
    const collapseBtn = screen.getByRole("button", { name: "Collapse sidebar" });
    await user.click(collapseBtn);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Expand sidebar" }));

    await user.click(screen.getByRole("link", { name: "Observability" }));
    await waitFor(() => {
      expect(screen.getByText("Advanced Observability")).toBeInTheDocument();
      expect(screen.getByText(/12.5 ms P50/)).toBeInTheDocument();
      expect(screen.getByText("Backup Intelligence")).toBeInTheDocument();
      expect(screen.getByText(/Central Telegram Bot/)).toBeInTheDocument();
      expect(screen.getByText(/@KiranaIQ_Omkulkarni_bot/)).toBeInTheDocument();
    });
  });
});
