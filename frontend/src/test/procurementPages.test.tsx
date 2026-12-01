import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

function mockProcurementApi(url: string) {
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
          csrf_token: "csrf-p4",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/products")) {
    return Promise.resolve(
      new Response(
        JSON.stringify([
          {
            id: 1,
            sku_code: "SGR-500G",
            name: "Madhur Sugar",
            brand: "Madhur",
            category: "Staples",
            pack_size_label: "500g",
            pack_value: "500.000",
            pack_unit: "g",
            canonical_unit_key: "500_g",
            is_active: true,
            purchase_count: 2,
            latest_unit_price_paise: 4600,
            mapped_raw_descriptions: ["MADHUR SUGAR 500G"],
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.endsWith("/api/v1/suppliers/1")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          id: 1,
          name: "Shree Ganesh Agencies",
          normalized_name: "shree ganesh agencies",
          phone: "9876543210",
          gstin: "27AABCS1429B1Z5",
          is_active: true,
          verified_invoices_count: 1,
          verified_purchases_count: 1,
          total_spend_paise: 46000,
          last_purchase_date: "2026-12-01",
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
          recent_invoices: [
            {
              id: 10,
              invoice_uid: "INV-20261201-01",
              invoice_number: "SGA-101",
              invoice_date: "2026-12-01",
              total_paise: 46000,
              status: "POSTED",
            },
          ],
          recent_purchases: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/suppliers")) {
    return Promise.resolve(
      new Response(
        JSON.stringify([
          {
            id: 1,
            name: "Shree Ganesh Agencies",
            normalized_name: "shree ganesh agencies",
            phone: "9876543210",
            gstin: "27AABCS1429B1Z5",
            is_active: true,
            verified_invoices_count: 1,
            verified_purchases_count: 1,
            total_spend_paise: 46000,
            last_purchase_date: "2026-12-01",
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/purchases")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          items: [
            {
              id: 1,
              invoice_id: 10,
              invoice_uid: "INV-20261201-01",
              invoice_number: "SGA-101",
              product_id: 1,
              product_sku: "SGR-500G",
              product_name: "Madhur Sugar",
              pack_size_label: "500g",
              supplier_id: 1,
              supplier_name: "Shree Ganesh Agencies",
              purchase_date: "2026-12-01",
              quantity: "5.000",
              unit: "kg",
              normalized_quantity: "10.000",
              net_amount_paise: 46000,
              normalized_unit_price_paise: 4600,
              canonical_unit_key: "500_g",
              standard_base_rate_paise: 9200,
              standard_base_unit_label: "1 kg",
              is_comparable: true,
              exclusion_reason: null,
              created_at: "2026-12-01T00:00:00Z",
            },
          ],
          total: 1,
          total_net_amount_paise: 46000,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/intelligence/products/1")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          summary: {
            product_id: 1,
            sku_code: "SGR-500G",
            product_name: "Madhur Sugar",
            brand: "Madhur",
            category: "Staples",
            pack_size_label: "500g",
            canonical_unit_key: "500_g",
            standard_base_unit_label: "1 kg",
            supplier_count: 2,
            purchase_count: 2,
            excluded_count: 1,
            latest_rate_paise: 4600,
            latest_supplier_name: "Shree Ganesh Agencies",
            latest_purchase_date: "2026-12-01",
            best_historical_rate_paise: 4600,
            best_supplier_name: "Shree Ganesh Agencies",
            best_purchase_date: "2026-12-01",
            best_standard_base_rate_paise: 9200,
            highest_historical_rate_paise: 5000,
            highest_supplier_name: "Patel FMCG",
            average_historical_rate_paise: 4800,
            price_diff_paise: 400,
            pct_diff: "8.70",
            is_meaningful_gap: true,
          },
          suppliers: [
            {
              supplier_id: 1,
              supplier_name: "Shree Ganesh Agencies",
              latest_rate_paise: 4600,
              best_rate_paise: 4600,
              average_rate_paise: 4600,
              purchase_count: 1,
              last_purchase_date: "2026-12-01",
              total_normalized_quantity: "10.000",
            },
          ],
          trend: [
            {
              purchase_date: "2026-12-01",
              supplier_id: 1,
              supplier_name: "Shree Ganesh Agencies",
              unit_price_paise: 4600,
              invoice_number: "SGA-101",
            },
          ],
          excluded_purchases: [
            {
              purchase_id: 99,
              invoice_uid: "INV-EXC-01",
              supplier_name: "Bulk Co",
              purchase_date: "2026-12-01",
              raw_quantity: "2.000",
              raw_unit: "carton",
              reason: "Ambiguous bulk container 'carton' excluded.",
            },
          ],
          disclaimer: "All comparisons reflect verified historical purchase invoices only.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/intelligence/products")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({
          items: [
            {
              product_id: 1,
              sku_code: "SGR-500G",
              product_name: "Madhur Sugar",
              brand: "Madhur",
              category: "Staples",
              pack_size_label: "500g",
              canonical_unit_key: "500_g",
              standard_base_unit_label: "1 kg",
              supplier_count: 2,
              purchase_count: 2,
              excluded_count: 1,
              latest_rate_paise: 4600,
              latest_supplier_name: "Shree Ganesh Agencies",
              latest_purchase_date: "2026-12-01",
              best_historical_rate_paise: 4600,
              best_supplier_name: "Shree Ganesh Agencies",
              best_purchase_date: "2026-12-01",
              best_standard_base_rate_paise: 9200,
              highest_historical_rate_paise: 5000,
              highest_supplier_name: "Patel FMCG",
              average_historical_rate_paise: 4800,
              price_diff_paise: 400,
              pct_diff: "8.70",
              is_meaningful_gap: true,
            },
          ],
          lookback_days: 90,
          min_gap_pct: 2,
          total_excluded_records: 1,
          disclaimer: "All comparisons reflect verified historical purchase invoices only.",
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
          total_verified_purchases_paise: 96000,
          total_verified_purchases_count: 2,
          total_invoices_processed: 2,
          pending_review_invoices: 0,
          posted_invoices_count: 2,
          active_suppliers_count: 2,
          tracked_products_count: 1,
          spend_trend: [{ date: "2026-12-01", spend_paise: 96000, purchase_count: 2 }],
          supplier_insights: [
            {
              supplier_id: 1,
              supplier_name: "Shree Ganesh Agencies",
              verified_invoices_count: 1,
              total_spend_paise: 46000,
              best_rate_wins: 1,
              compared_products_count: 1,
            },
          ],
          meaningful_price_differences: [
            {
              product_id: 1,
              product_name: "Madhur Sugar",
              pack_size_label: "500g",
              high_supplier_name: "Patel FMCG",
              low_supplier_name: "Shree Ganesh Agencies",
              high_rate_paise: 5000,
              low_rate_paise: 4600,
              price_diff_paise: 400,
              pct_diff: "8.70",
              latest_purchase_date: "2026-12-01",
            },
          ],
          disclaimer: "Historical rates only.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  if (url.includes("/api/v1/invoices")) {
    return Promise.resolve(
      new Response(
        JSON.stringify({ items: [], total: 0, status_counts: { ALL: 0, POSTED: 2 } }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
  }
  return Promise.resolve(new Response("{}", { status: 200 }));
}

describe("Phase 4 Procurement Intelligence Pages", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    window.localStorage.clear();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) =>
      mockProcurementApi(String(input)),
    );
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    expect(errorSpy).not.toHaveBeenCalled();
    vi.restoreAllMocks();
  });

  it("renders ProductsPage with canonical unit keys, raw mappings, and creation modal", async () => {
    window.history.pushState({}, "", "/products");
    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Madhur Sugar")).toBeInTheDocument();
      expect(screen.getByText("key: 500_g")).toBeInTheDocument();
      expect(screen.getByText("MADHUR SUGAR 500G")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "New Product" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("renders SuppliersPage and opens purchase history modal", async () => {
    window.history.pushState({}, "", "/suppliers");
    render(<App />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText("Shree Ganesh Agencies")).toBeInTheDocument();
      expect(screen.getByText("₹460.00")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "History" }));
    await waitFor(() => {
      expect(screen.getByText("SGA-101")).toBeInTheDocument();
    });
  });

  it("renders PurchaseLedgerPage with normalized rates and CSV export link", async () => {
    window.history.pushState({}, "", "/ledger");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Madhur Sugar")).toBeInTheDocument();
      expect(screen.getByText("10.000 × 500_g")).toBeInTheDocument();
      expect(screen.getByText("(₹92.00/1 kg)")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Export CSV/i })).toHaveAttribute(
        "href",
        "/api/v1/purchases/export/csv",
      );
    });
  });

  it("renders PriceIntelligencePage with historical comparisons, exclusions, and trend chart", async () => {
    window.history.pushState({}, "", "/intelligence");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Historical Purchase Basis/i)).toBeInTheDocument();
      expect(screen.getByText("8.70%")).toBeInTheDocument();
      expect(screen.getByText("Supplier Breakdown — Madhur Sugar")).toBeInTheDocument();
      expect(screen.getByText("Excluded from Comparison (1)")).toBeInTheDocument();
    });
  });

  it("renders OverviewPage with live DB totals and rate differences", async () => {
    window.history.pushState({}, "", "/");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("₹960.00")).toBeInTheDocument();
      expect(screen.getByText("Madhur Sugar")).toBeInTheDocument();
      expect(screen.getByText("+8.70%")).toBeInTheDocument();
    });
  });
});
