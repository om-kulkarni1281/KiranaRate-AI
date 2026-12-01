import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { OverviewPreview } from "@/preview/OverviewPreview";
import { InvoicesPreview } from "@/preview/InvoicesPreview";
import { InvoiceReviewPreview } from "@/preview/InvoiceReviewPreview";

describe("Phase 2A Visual Previews", () => {
  it("renders Overview Dashboard preview with KPIs, trends, alerts, and collapsible sidebar", async () => {
    render(
      <MemoryRouter initialEntries={["/preview/overview"]}>
        <Routes>
          <Route path="/preview/overview" element={<OverviewPreview />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByText("Total Verified Purchases")).toBeInTheDocument();
    expect(screen.getByText("₹2,84,650")).toBeInTheDocument();
    expect(screen.getByText("Verified Purchase Trends")).toBeInTheDocument();
    expect(screen.getByText("Recent Price Alerts")).toBeInTheDocument();
    expect(screen.getByText("Supplier Rate Insights")).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
  });

  it("renders Invoice Management preview with working status filter tabs and search", async () => {
    render(
      <MemoryRouter initialEntries={["/preview/invoices"]}>
        <Routes>
          <Route path="/preview/invoices" element={<InvoicesPreview />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByRole("heading", { name: "Invoices" })).toBeInTheDocument();
    expect(screen.getByText("SGA/26-27/4812")).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /Posted/i }));
    expect(screen.getByText("BLJ-7721")).toBeInTheDocument();
    expect(screen.queryByText("SGA/26-27/4812")).not.toBeInTheDocument();
  });

  it("renders Two-Panel Invoice Review preview with viewer, editable rows, and approve/reject actions", () => {
    render(
      <MemoryRouter initialEntries={["/preview/review"]}>
        <Routes>
          <Route path="/preview/review" element={<InvoiceReviewPreview />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("Original Invoice Document")).toBeInTheDocument();
    expect(screen.getByText("Invoice Header & Supplier Confirmation")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve & Post to Ledger/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Reject Invoice/i })).toBeInTheDocument();
    expect(screen.getByText(/Unmatched SKU/i)).toBeInTheDocument();
  });
});
