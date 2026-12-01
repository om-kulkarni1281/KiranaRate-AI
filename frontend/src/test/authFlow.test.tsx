import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

describe("Phase 1 Authentication & Foundation Routing", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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

  it("routes to login when admin exists and signs in cleanly", async () => {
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

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Sign in to KiranaIQ")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("Username or Email"), "store_owner");
    await user.type(screen.getByLabelText("Password"), "Password123");
    await user.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByText("KiranaIQ V2 · Foundation Ready")).toBeInTheDocument();
      expect(screen.getByText("connected")).toBeInTheDocument();
    });
  });
});
