import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OverviewPreview } from "@/preview/OverviewPreview";
import { InvoicesPreview } from "@/preview/InvoicesPreview";
import { InvoiceReviewPreview } from "@/preview/InvoiceReviewPreview";

describe("Phase 2A Visual Previews Quality Check", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    window.localStorage.clear();
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    expect(errorSpy).not.toHaveBeenCalled();
    errorSpy.mockRestore();
  });

  it("verifies Overview preview, collapsible sidebar persistence, tooltips, and mobile drawer", async () => {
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
    expect(window.localStorage.getItem("kiranaiq_v2_preview_sidebar_collapsed")).toBe("true");
    expect(screen.getByRole("tooltip", { name: "Overview" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close navigation menu" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("verifies Invoice Management filters, search, supplier filter, reset, and retry feedback", async () => {
    render(
      <MemoryRouter initialEntries={["/preview/invoices"]}>
        <Routes>
          <Route path="/preview/invoices" element={<InvoicesPreview />} />
        </Routes>
      </MemoryRouter>,
    );

    const user = userEvent.setup();
    expect(screen.getByText("SGA/26-27/4812")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Posted/i }));
    expect(screen.getByText("BLJ-7721")).toBeInTheDocument();
    expect(screen.queryByText("SGA/26-27/4812")).not.toBeInTheDocument();

    await user.selectOptions(
      screen.getByLabelText("Filter by supplier"),
      "Metro Cash & Carry India",
    );
    expect(screen.getByText("MCC-891004")).toBeInTheDocument();
    expect(screen.queryByText("BLJ-7721")).not.toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("Search invoice # or supplier..."), "NO_MATCH_999");
    expect(screen.getByText("No invoices match your current filter criteria.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(screen.getByText("SGA/26-27/4812")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(screen.getByRole("status")).toHaveTextContent(/no database changes/i);
  });

  it("verifies Two-Panel Invoice Review viewer controls, SKU mapping, balance check, and actions", async () => {
    render(
      <MemoryRouter initialEntries={["/preview/review"]}>
        <Routes>
          <Route path="/preview/review" element={<InvoiceReviewPreview />} />
        </Routes>
      </MemoryRouter>,
    );

    const user = userEvent.setup();
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("Total Balanced")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(screen.getByText("115%")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Toggle high contrast" }));
    expect(screen.getByRole("button", { name: "Toggle high contrast" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(screen.getByRole("button", { name: "Reset viewer" }));
    expect(screen.getByText("100%")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Add SKU" }));
    expect(screen.queryByText(/Unmatched SKU/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Approve & Post to Ledger/i }));
    expect(screen.getByText("POSTED")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/no database written/i);

    await user.click(screen.getByRole("button", { name: /Reject Invoice/i }));
    expect(screen.getByText("REJECTED")).toBeInTheDocument();
  });
});
