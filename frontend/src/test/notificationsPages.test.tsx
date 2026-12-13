import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

describe("Phase 5 Alerts & Settings Notifications UI", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    expect(errorSpy).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });

  it("renders AlertsPage with disclaimer, acknowledge flow, and notification retry", async () => {
    window.history.pushState({}, "", "/alerts");
    let alertStatus = "OPEN";
    let retryCalled = false;

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.endsWith("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              needs_setup: false,
              authenticated: true,
              user: { id: 1, username: "owner", email: "owner@store.in", role: "ADMIN", is_active: true, created_at: "2026-12-01T00:00:00Z" },
              csrf_token: "csrf-5",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/alerts/1/status") && method === "PATCH") {
        alertStatus = "ACKNOWLEDGED";
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 1,
              alert_type: "SUPPLIER_GAP",
              product_id: 1,
              product_name: "Madhur Sugar",
              sku_code: "SUG-1KG",
              pack_size_label: "1 kg",
              category: "Staples",
              canonical_unit_key: "1000_g",
              high_supplier_id: 2,
              high_supplier_name: "Laxmi Traders",
              low_supplier_id: 1,
              low_supplier_name: "Balaji Wholesale",
              high_unit_price_paise: 5000,
              low_unit_price_paise: 4600,
              baseline_unit_price_paise: null,
              price_diff_paise: 400,
              pct_diff: "8.70",
              high_purchase_date: "2026-12-01",
              low_purchase_date: "2026-11-26",
              explanation: "Historical difference.",
              status: alertStatus,
              created_at: "2026-12-01T08:00:00Z",
              latest_notification: { id: 10, status: "FAILED", attempt_count: 1, sent_at: null, error_message: "Timeout" },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/alerts")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: 1,
                  alert_type: "SUPPLIER_GAP",
                  product_id: 1,
                  product_name: "Madhur Sugar",
                  sku_code: "SUG-1KG",
                  pack_size_label: "1 kg",
                  category: "Staples",
                  canonical_unit_key: "1000_g",
                  high_supplier_id: 2,
                  high_supplier_name: "Laxmi Traders",
                  low_supplier_id: 1,
                  low_supplier_name: "Balaji Wholesale",
                  high_unit_price_paise: 5000,
                  low_unit_price_paise: 4600,
                  baseline_unit_price_paise: null,
                  price_diff_paise: 400,
                  pct_diff: "8.70",
                  high_purchase_date: "2026-12-01",
                  low_purchase_date: "2026-11-26",
                  explanation: "Historical difference.",
                  status: alertStatus,
                  created_at: "2026-12-01T08:00:00Z",
                  latest_notification: { id: 10, status: "FAILED", attempt_count: 1, sent_at: null, error_message: "Timeout" },
                },
              ],
              total: 1,
              status_counts: { OPEN: alertStatus === "OPEN" ? 1 : 0, ACKNOWLEDGED: alertStatus === "ACKNOWLEDGED" ? 1 : 0, RESOLVED: 0, ALL: 1 },
              disclaimer: "All comparisons reflect verified historical purchase invoices only — not guaranteed current supplier quotations.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/notifications/logs/10/retry") && method === "POST") {
        retryCalled = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 10,
              alert_id: 1,
              event_type: "PRICE_ALERT",
              channel: "telegram",
              recipient_masked: "****3322",
              status: "PENDING",
              attempt_count: 1,
              max_attempts: 4,
              next_retry_at: null,
              last_attempt_at: null,
              sent_at: null,
              external_message_id: null,
              payload_preview: "Madhur Sugar gap",
              error_message: null,
              created_at: "2026-12-01T08:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.includes("/api/v1/notifications/logs")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: 10,
                  alert_id: 1,
                  event_type: "PRICE_ALERT",
                  channel: "telegram",
                  recipient_masked: "****3322",
                  status: retryCalled ? "PENDING" : "FAILED",
                  attempt_count: 1,
                  max_attempts: 4,
                  next_retry_at: null,
                  last_attempt_at: "2026-12-01T08:01:00Z",
                  sent_at: null,
                  external_message_id: null,
                  payload_preview: "Madhur Sugar gap",
                  error_message: retryCalled ? null : "Telegram API request timed out.",
                  created_at: "2026-12-01T08:00:00Z",
                },
              ],
              total: 1,
              status_counts: { PENDING: retryCalled ? 1 : 0, SENT: 0, FAILED: retryCalled ? 0 : 1, MOCK_SENT: 0, ALL: 1 },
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
      expect(screen.getByText("Madhur Sugar")).toBeInTheDocument();
      expect(screen.getByText(/not guaranteed current supplier quotations/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Acknowledge" }));
    await waitFor(() => {
      expect(screen.getByText("Alert for Madhur Sugar marked ACKNOWLEDGED.")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Notification History/i }));
    await waitFor(() => {
      expect(screen.getByText("Telegram API request timed out.")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(retryCalled).toBe(true);
      expect(screen.getByText("Notification queued for retry.")).toBeInTheDocument();
    });
  });

  it("renders SettingsPage Telegram linking, preferences save, and test notification", async () => {
    window.history.pushState({}, "", "/settings");
    let savedFreq = "IMMEDIATE";
    let savedQuiet = false;
    let testSent = false;

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.endsWith("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              needs_setup: false,
              authenticated: true,
              user: { id: 1, username: "owner", email: "owner@store.in", role: "ADMIN", is_active: true, created_at: "2026-12-01T00:00:00Z" },
              csrf_token: "csrf-5",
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

      if (url.endsWith("/api/v1/notifications/telegram/link-token") && method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              verification_token: "KRIQ_testtoken123",
              start_command: "/start KRIQ_testtoken123",
              expires_at: "2026-12-01T12:15:00Z",
              bot_username: "KiranaIQMockBot",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/notifications/test") && method === "POST") {
        testSent = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              log: {
                id: 99,
                alert_id: null,
                event_type: "TEST_NOTIFICATION",
                channel: "telegram",
                recipient_masked: "****4321",
                status: "SENT",
                attempt_count: 1,
                max_attempts: 1,
                next_retry_at: null,
                last_attempt_at: "2026-12-01T12:00:00Z",
                sent_at: "2026-12-01T12:00:00Z",
                external_message_id: "mock-tg-1",
                payload_preview: "KiranaIQ Telegram Connection Test",
                error_message: null,
                created_at: "2026-12-01T12:00:00Z",
              },
              delivered: true,
              message: "Test notification delivered successfully.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/notifications/preferences")) {
        if (method === "PUT") {
          const body = JSON.parse(String(init?.body ?? "{}"));
          savedFreq = body.frequency;
          savedQuiet = body.quiet_hours_enabled;
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              telegram_enabled: true,
              min_price_diff_pct: "2.00",
              min_price_diff_paise: 100,
              frequency: savedFreq,
              preferred_categories: ["Staples"],
              quiet_hours_enabled: savedQuiet,
              quiet_hours_start: "22:00",
              quiet_hours_end: "07:00",
              timezone_name: "Asia/Kolkata",
              max_alerts_per_day: 10,
              telegram_connected: true,
              telegram_username: "ramesh_kirana",
              telegram_chat_masked: "****4321",
              telegram_linked_at: "2026-12-01T00:00:00Z",
              notification_provider: "mock",
              bot_token_configured: true,
              webhook_secret_configured: true,
              bot_username: "KiranaIQMockBot",
              available_categories: ["Staples", "Dairy"],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(<App />);
    const user = userEvent.setup();

    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: /System Diagnostics/i })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: /Telegram & Alerts/i }));

    await waitFor(() => {
      expect(screen.getByText("Connect Your Telegram")).toBeInTheDocument();
      expect(screen.getByText(/@ramesh_kirana/)).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Relink Telegram" }));
    await waitFor(() => {
      expect(screen.getByText("/start KRIQ_testtoken123")).toBeInTheDocument();
      expect(openSpy).toHaveBeenCalledWith(
        "https://t.me/KiranaIQMockBot?start=KRIQ_testtoken123",
        "_blank",
        "noopener,noreferrer",
      );
    });

    await user.click(screen.getByRole("button", { name: "Send Test Notification" }));
    await waitFor(() => {
      expect(testSent).toBe(true);
      expect(screen.getByText("Test notification delivered successfully.")).toBeInTheDocument();
    });

    await user.selectOptions(screen.getByDisplayValue("Immediate (Send as soon as bill approved)"), "DAILY_DIGEST");
    await user.click(screen.getByRole("button", { name: "Save Preferences" }));
    await waitFor(() => {
      expect(savedFreq).toBe("DAILY_DIGEST");
      expect(screen.getByText("Notification preferences saved.")).toBeInTheDocument();
    });
  });

  it("shows Telegram popup when disconnected, dismisses for current session only, and hides when connected", async () => {
    window.history.pushState({}, "", "/");
    let deferApiCalled = false;
    let telegramConnected = false;
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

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
                id: 10,
                username: "new_owner",
                email: "new@store.in",
                role: "STORE_OWNER",
                is_active: true,
                created_at: "2026-12-11T00:00:00Z",
              },
              csrf_token: "csrf-new",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/notifications/preferences")) {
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
              telegram_connected: telegramConnected,
              telegram_username: telegramConnected ? "store_owner_tg" : null,
              telegram_chat_masked: telegramConnected ? "***1234" : null,
              telegram_linked_at: telegramConnected ? "2026-12-13T00:00:00Z" : null,
              notification_provider: "telegram",
              bot_token_configured: true,
              webhook_secret_configured: false,
              bot_username: "KiranaIQ_Omkulkarni_bot",
              available_categories: [],
              show_telegram_onboarding_modal: !telegramConnected,
              telegram_onboarding_deferred: false,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/notifications/telegram/link-token") && method === "POST") {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              verification_token: "KRIQ_firstlogin123",
              start_command: "/start KRIQ_firstlogin123",
              expires_at: "2026-12-11T23:59:00Z",
              bot_username: "KiranaIQ_Omkulkarni_bot",
              deep_link_url: "https://t.me/KiranaIQ_Omkulkarni_bot?start=KRIQ_firstlogin123",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      if (url.endsWith("/api/v1/notifications/telegram/onboarding/defer") && method === "POST") {
        deferApiCalled = true;
        return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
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

      return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 }));
    });

    const firstMount = render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "Connect Your Telegram" })).toBeInTheDocument();
    });
    expect(screen.queryByText("Shop Setup Progress")).not.toBeInTheDocument();
    expect(screen.getByText("1. Connect")).toBeInTheDocument();
    expect(screen.getByText("2. Open Bot")).toBeInTheDocument();
    expect(screen.getByText("3. Press Start")).toBeInTheDocument();
    expect(screen.queryByText("4. Done")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Connect Telegram" }));
    await waitFor(() => {
      expect(openSpy).toHaveBeenCalledWith(
        "https://t.me/KiranaIQ_Omkulkarni_bot?start=KRIQ_firstlogin123",
        "_blank",
        "noopener,noreferrer",
      );
    });

    await user.click(screen.getByRole("button", { name: "Do This Later" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Connect Your Telegram" })).not.toBeInTheDocument();
    });
    expect(deferApiCalled).toBe(false);
    expect(window.sessionStorage.getItem("kiranaiq_telegram_modal_dismissed:10")).toBe("1");
    expect(window.localStorage.getItem("kiranaiq_telegram_modal_dismissed:10")).toBeNull();

    // Same browser session refresh keeps popup hidden
    firstMount.unmount();
    const sameSessionMount = render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
      expect(screen.queryByRole("dialog", { name: "Connect Your Telegram" })).not.toBeInTheDocument();
    });

    // New browser session (sessionStorage cleared) shows popup again while still disconnected
    sameSessionMount.unmount();
    window.sessionStorage.clear();
    const newSessionMount = render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "Connect Your Telegram" })).toBeInTheDocument();
    });

    // Connected users never see the popup in new sessions
    newSessionMount.unmount();
    window.sessionStorage.clear();
    telegramConnected = true;
    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
      expect(screen.queryByRole("dialog", { name: "Connect Your Telegram" })).not.toBeInTheDocument();
    });
  });
});
