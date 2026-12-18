import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

describe("Phase 1 Authentication & Routing into Production Shell", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    window.history.pushState({}, "", "/");
  });

  it("routes to first-time admin setup when needs_setup is true", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          needs_setup: true,
          authenticated: false,
          user: null,
          csrf_token: "csrf-1",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Create Admin Account")).toBeInTheDocument();
    });
  });

  it("routes to login when admin exists and lands on Overview inside AppShell", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: false,
            user: null,
            csrf_token: "csrf-initial",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: true,
            user: {
              id: 1,
              username: "store_owner",
              email: "owner@store.in",
              role: "ADMIN",
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
            csrf_token: "csrf-authed",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: true,
            user: {
              id: 1,
              username: "store_owner",
              email: "owner@store.in",
              role: "ADMIN",
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
            csrf_token: "csrf-authed",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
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
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [],
            total: 0,
            status_counts: { ALL: 0, PENDING_REVIEW: 0, POSTED: 0, APPROVED: 0 },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
      expect(screen.getByText("Smarter Purchasing. Better Business.")).toBeInTheDocument();
    });

    const passwordInput = screen.getByLabelText("Password");
    expect(passwordInput).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(passwordInput).toHaveAttribute("type", "text");

    await user.type(screen.getByLabelText("Username or Email"), "store_owner");
    await user.type(passwordInput, "Password123");
    await user.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
      expect(screen.getByText("Total Verified Purchases")).toBeInTheDocument();
    });
  });

  it("navigates from Sign In to Create Account, validates inputs, registers, and redirects to Sign In", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: false,
            user: null,
            csrf_token: "csrf-login",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: 2,
            store_id: 2,
            store_name: "Ganesh Kirana",
            owner_name: "Ramesh Kulkarni",
            username: "ramesh_k",
            email: "ramesh@ganesh.in",
            role: "STORE_OWNER",
            is_active: true,
            created_at: "2026-12-02T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: false,
            user: null,
            csrf_token: "csrf-after-reg",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("link", { name: "Create Account" }));

    await waitFor(() => {
      expect(screen.getByText("Create KiranaIQ Account")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("Store Name"), "Ganesh Kirana");
    await user.type(screen.getByLabelText("Owner Name"), "Ramesh Kulkarni");
    await user.type(screen.getByLabelText("Email Address"), "ramesh@ganesh.in");
    await user.type(screen.getByLabelText("Username"), "ramesh_k");
    await user.type(screen.getByLabelText("Password"), "Password123");
    await user.type(screen.getByLabelText("Confirm Password"), "Mismatch123");
    await user.click(screen.getByRole("button", { name: "Create Account" }));

    await waitFor(() => {
      expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();
    });

    await user.clear(screen.getByLabelText("Confirm Password"));
    await user.type(screen.getByLabelText("Confirm Password"), "Password123");
    await user.click(screen.getByRole("button", { name: "Create Account" }));

    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
      expect(
        screen.getByText("Account created for Ganesh Kirana. Sign in to continue."),
      ).toBeInTheDocument();
    });
  });

  it("displays backend error message when login fails", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: false,
            user: null,
            csrf_token: "csrf-err",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Invalid username/email or password." }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      );

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("Username or Email"), "wrong_user");
    await user.type(screen.getByLabelText("Password"), "WrongPass123");
    await user.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid username/email or password.");
    });
  });

  it("allows navigating between Create Admin Account and Sign In when needs_setup is true and preserves /setup on refresh", async () => {
    window.history.pushState({}, "", "/setup");
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          needs_setup: true,
          authenticated: false,
          user: null,
          csrf_token: "csrf-setup",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Create Admin Account")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Sign In" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("link", { name: "Sign In" }));
    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Create Admin Account" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("link", { name: "Create Admin Account" }));
    await waitFor(() => {
      expect(screen.getByText("Create Admin Account")).toBeInTheDocument();
    });
  });

  it("redirects /setup to Sign In when an admin/account already exists", async () => {
    window.history.pushState({}, "", "/setup");
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          needs_setup: false,
          authenticated: false,
          user: null,
          csrf_token: "csrf-existing",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
    });
  });

  it("shows waking-up state and then retry fallback when /auth/status fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Service unavailable"));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Waking up server...")).toBeInTheDocument();
    });

    await waitFor(
      () => {
        expect(screen.getByText("Unable to connect to KiranaIQ")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
      },
      { timeout: 5000 },
    );
  });

  it("completes the 3-step Forgot Password OTP flow from Sign In", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: false,
            user: null,
            csrf_token: "csrf-fp",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            message: "If an account with that email exists, a 6-digit verification code has been sent.",
            cooldown_seconds: 60,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            verified: true,
            reset_token: "reset-tok-123",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            status: "password_reset",
            message: "Password reset successful. Sign in with your new password.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            needs_setup: false,
            authenticated: false,
            user: null,
            csrf_token: "csrf-fp-2",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Forgot Password?" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("link", { name: "Forgot Password?" }));
    await waitFor(() => {
      expect(screen.getByText("Reset your password")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("Registered Email"), "owner@store.in");
    await user.click(screen.getByRole("button", { name: "Send Verification Code" }));

    await waitFor(() => {
      expect(screen.getByText("Enter verification code")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("6-Digit Verification Code"), "123456");
    await user.click(screen.getByRole("button", { name: "Verify Code" }));

    await waitFor(() => {
      expect(screen.getByText("Set new password")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("New Password"), "NewStrongPass9");
    await user.type(screen.getByLabelText("Confirm New Password"), "NewStrongPass9");
    await user.click(screen.getByRole("button", { name: "Reset Password" }));

    await waitFor(() => {
      expect(screen.getByText("Welcome back")).toBeInTheDocument();
      expect(
        screen.getByText("Password reset successful. Sign in with your new password."),
      ).toBeInTheDocument();
    });
  });
});
