import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider, useToast } from "@/components/ui/toast";

function ToastHarness() {
  const toast = useToast();
  return (
    <div>
      <button type="button" onClick={() => toast.success("Draft saved.")}>
        Trigger Success
      </button>
      <button type="button" onClick={() => toast.error("Network timeout occurred.")}>
        Trigger Error
      </button>
      <button
        type="button"
        onClick={() =>
          toast.error("Unit mismatch on line 1", {
            title: "Approval blocked",
            persistent: true,
            dedupeKey: "approve-err",
          })
        }
      >
        Trigger Critical Error
      </button>
      <button type="button" onClick={() => toast.warning("Offline queue active.")}>
        Trigger Warning
      </button>
      <button type="button" onClick={() => toast.info("Totals reconciled.")}>
        Trigger Info
      </button>
      <button
        type="button"
        onClick={() =>
          toast.error("Validation failed; Missing supplier; Unmatched SKU on line 2; Total mismatch; Extra issue")
        }
      >
        Trigger Multi Error
      </button>
    </div>
  );
}

describe("ToastProvider & ToastViewport", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders success/error/warning/info styles, auto-dismisses, and supports manual dismissal", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );

    fireEvent.click(screen.getByText("Trigger Success"));
    expect(screen.getByText("Draft saved.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveClass("bg-[#F0FDF4]");
    expect(screen.getByLabelText("Notifications")).toHaveClass("fixed", "inset-0", "z-[100]", "items-center", "justify-center");
    expect(screen.getByRole("button", { name: "OK" })).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(3600);
    });
    expect(screen.queryByText("Draft saved.")).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Trigger Warning"));
    expect(screen.getByText("Offline queue active.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveClass("bg-amber-50");

    fireEvent.click(screen.getByLabelText("Dismiss notification"));
    expect(screen.queryByText("Offline queue active.")).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Trigger Info"));
    expect(screen.getByText("Totals reconciled.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveClass("bg-sky-50");

    fireEvent.click(screen.getByText("Trigger Error"));
    expect(screen.getByText("Network timeout occurred.")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(6100);
    });
    expect(screen.queryByText("Network timeout occurred.")).not.toBeInTheDocument();
  });

  it("deduplicates identical errors, keeps critical errors persistent, and formats multi-errors", () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );

    // Duplicate triggers only render once
    fireEvent.click(screen.getByText("Trigger Critical Error"));
    fireEvent.click(screen.getByText("Trigger Critical Error"));
    expect(screen.getAllByText("Unit mismatch on line 1")).toHaveLength(1);
    expect(screen.getByText("Approval blocked")).toBeInTheDocument();

    // Critical persistent error stays visible past normal auto-dismiss window
    act(() => {
      vi.advanceTimersByTime(10000);
    });
    expect(screen.getByText("Unit mismatch on line 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Acknowledge" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge" }));
    expect(screen.queryByText("Unit mismatch on line 1")).not.toBeInTheDocument();

    // Multi-error formats cleanly with bullet cap
    fireEvent.click(screen.getByText("Trigger Multi Error"));
    expect(screen.getByText("Validation failed")).toBeInTheDocument();
    expect(screen.getByText("Missing supplier")).toBeInTheDocument();
    expect(screen.getByText("+1 more issue(s)")).toBeInTheDocument();
  });
});
