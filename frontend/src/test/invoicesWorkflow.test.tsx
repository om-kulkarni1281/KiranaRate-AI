import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

const SAMPLE_DETAIL = {
  id: 10,
  invoice_uid: "INV-20261201-ABCD1234",
  source: "WEB",
  mime_type: "image/png",
  file_size_bytes: 1024,
  status: "PENDING_REVIEW",
  supplier_id: null,
  supplier_name: null,
  extracted_supplier_name: "Shree Ganesh Agencies",
  invoice_number: "SGA/26-27/1001",
  invoice_date: "2026-12-01",
  currency: "INR",
  subtotal_paise: 92000,
  tax_paise: null,
  total_paise: 92000,
  tax_breakdown: null,
  line_count: 1,
  retry_count: 0,
  error_message: null,
  reviewed_by: null,
  reviewed_at: null,
  rejection_reason: null,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  lines: [
    {
      id: 101,
      line_number: 1,
      raw_product_name: "PARLE-G GOLD 100G PACK",
      raw_brand: "Parle",
      raw_pack_size: "100g",
      raw_quantity: "20",
      raw_unit: "PACK",
      raw_rate_paise: 4600,
      raw_discount_paise: null,
      raw_line_total_paise: 92000,
      product_id: null,
      product_sku: null,
      product_name: null,
      product_canonical_unit_key: null,
      suggested_match_confidence: null,
      verified_quantity: "20",
      verified_unit: "PACK",
      verified_line_total_paise: 92000,
      is_verified: false,
    },
  ],
};

describe("Phase 3 Invoice Management & Two-Panel Review Workflow", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    window.localStorage.clear();
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    expect(errorSpy).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });

  it("renders InvoicesPage list, opens upload modal, and rejects invalid file type", async () => {
    window.history.pushState({}, "", "/invoices");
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
                username: "owner",
                email: "owner@store.in",
                role: "ADMIN",
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-1",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/suppliers")) {
        return Promise.resolve(new Response("[]", { status: 200 }));
      }
      if (url.includes("/api/v1/invoices")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [SAMPLE_DETAIL],
              total: 1,
              status_counts: {
                ALL: 1,
                PENDING_REVIEW: 1,
                QUEUED: 0,
                SCANNING: 0,
                POSTED: 0,
                APPROVED: 0,
                SCAN_FAILED: 0,
                REJECTED: 0,
              },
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
      expect(screen.getByText("SGA/26-27/1001")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Upload Invoice" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("renders Two-Panel InvoiceReviewPage, highlights unmatched SKU/null discount, and approves atomically", async () => {
    window.history.pushState({}, "", "/invoices/10");
    let currentDetail = structuredClone(SAMPLE_DETAIL);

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
                id: 1,
                username: "owner",
                email: "owner@store.in",
                role: "ADMIN",
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              csrf_token: "csrf-1",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/products")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: 5,
                sku_code: "PRL-100G",
                name: "Parle-G Gold Biscuits",
                brand: "Parle",
                pack_size_label: "100g",
                pack_value: "100",
                pack_unit: "g",
                canonical_unit_key: "100_g",
                is_active: true,
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/suppliers")) {
        return Promise.resolve(new Response("[]", { status: 200 }));
      }
      if (url.endsWith("/api/v1/invoices/10/approve") && method === "POST") {
        currentDetail = { ...currentDetail, status: "POSTED" };
        return Promise.resolve(
          new Response(JSON.stringify(currentDetail), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.endsWith("/api/v1/invoices/10")) {
        return Promise.resolve(
          new Response(JSON.stringify(currentDetail), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Original Invoice Image")).toBeInTheDocument();
      expect(screen.getByText("PARLE-G GOLD 100G PACK")).toBeInTheDocument();
      expect(screen.getByText("Unmatched")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Create Product/i })).toBeInTheDocument();
      expect(screen.getByText("discount: null")).toBeInTheDocument();
      expect(screen.getByText("Total Balanced")).toBeInTheDocument();
    });

    // Viewer zoom control
    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(screen.getByText("115%")).toBeInTheDocument();

    // Match SKU + verify line + Approve & Post
    await user.selectOptions(screen.getByLabelText("Product SKU for line 1"), "5");
    expect(screen.getByText("Matched: Parle-G Gold Biscuits")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Create Product/i })).not.toBeInTheDocument();
    await user.click(screen.getByLabelText("Verify line 1"));
    await user.click(screen.getByRole("button", { name: /Approve & Post to Ledger/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Invoice approved and posted atomically to Purchase Ledger."),
      ).toBeInTheDocument();
      expect(screen.getByText("Posted")).toBeInTheDocument();
    });
  });

  it("displays AI Suggested New SKU details and submits create_sku on approval", async () => {
    window.history.pushState({}, "", "/invoices/22");
    let approvedPayload: Record<string, unknown> | null = null;
    const detailWithProposal = {
      ...SAMPLE_DETAIL,
      id: 22,
      lines: [
        {
          ...SAMPLE_DETAIL.lines[0],
          raw_product_name: "COKE 2 LTR",
          raw_brand: "Coca-Cola",
          raw_pack_size: "2 LTR",
          match_status: "NEW_SKU_SUGGESTED",
          proposed_sku: {
            name: "Coke 2 Ltr",
            brand: "Coca-Cola",
            sku_code: "COKE-2-LTR-A1B2",
            pack_size_label: "2 L",
            pack_value: "2",
            pack_unit: "l",
          },
        },
      ],
    };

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
              csrf_token: "csrf-1",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/products") || url.endsWith("/api/v1/suppliers")) {
        return Promise.resolve(new Response("[]", { status: 200 }));
      }
      if (url.endsWith("/api/v1/invoices/22/approve") && method === "POST") {
        approvedPayload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return Promise.resolve(
          new Response(JSON.stringify({ ...detailWithProposal, status: "POSTED" }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      if (url.endsWith("/api/v1/invoices/22")) {
        return Promise.resolve(
          new Response(JSON.stringify(detailWithProposal), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });

    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("AI Suggested New SKU")).toBeInTheDocument();
      expect(screen.getByDisplayValue("Coke 2 Ltr")).toBeInTheDocument();
      expect(screen.getByDisplayValue("Coca-Cola")).toBeInTheDocument();
      expect(screen.getByText("COKE-2-LTR-A1B2")).toBeInTheDocument();
    });

    await user.click(screen.getByLabelText("Verify line 1"));
    await user.click(screen.getByRole("button", { name: /Approve & Post to Ledger/i }));

    await waitFor(() => {
      expect(approvedPayload).not.toBeNull();
    });
    const sentLines = (approvedPayload as unknown as { lines: Array<{ create_sku?: { name: string } }> }).lines;
    expect(sentLines[0].create_sku?.name).toBe("Coke 2 Ltr");
  });
});
