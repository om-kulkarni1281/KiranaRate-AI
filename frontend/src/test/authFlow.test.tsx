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
      expect(screen.getByText("Sign in to KiranaIQ")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("Username or Email"), "store_owner");
    await user.type(screen.getByLabelText("Password"), "Password123");
    await user.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
      expect(screen.getByText("Total Verified Purchases")).toBeInTheDocument();
    });
  });
});
