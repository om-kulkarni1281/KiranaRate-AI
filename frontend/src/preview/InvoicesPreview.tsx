import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Search, Upload, RotateCw, MessageSquare, Globe } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PreviewShell } from "@/preview/PreviewShell";
import { PREVIEW_INVOICES, type PreviewInvoiceRow } from "@/preview/mockData";

type FilterKey = "ALL" | "PENDING_REVIEW" | "PROCESSING" | "POSTED" | "SCAN_FAILED" | "REJECTED";

const FILTER_TABS: { key: FilterKey; label: string }[] = [
  { key: "ALL", label: "All" },
  { key: "PENDING_REVIEW", label: "Needs Review" },
  { key: "PROCESSING", label: "Queued / Scanning" },
  { key: "POSTED", label: "Posted" },
  { key: "SCAN_FAILED", label: "Failed" },
  { key: "REJECTED", label: "Rejected" },
];

function StatusPill({ status }: { status: PreviewInvoiceRow["status"] }) {
  const map: Record<PreviewInvoiceRow["status"], { text: string; dot: string; cls: string }> = {
    PENDING_REVIEW: {
      text: "Needs Review",
      dot: "bg-amber-500",
      cls: "border-amber-200 bg-amber-50 text-amber-800",
    },
    POSTED: {
      text: "Posted",
      dot: "bg-[#166534]",
      cls: "border-emerald-200 bg-emerald-50 text-[#14532D]",
    },
    SCANNING: {
      text: "Scanning",
      dot: "bg-sky-500",
      cls: "border-sky-200 bg-sky-50 text-sky-800",
    },
    QUEUED: {
      text: "Queued",
      dot: "bg-slate-400",
      cls: "border-slate-200 bg-slate-50 text-slate-700",
    },
    SCAN_FAILED: {
      text: "Scan Failed",
      dot: "bg-rose-500",
      cls: "border-rose-200 bg-rose-50 text-rose-800",
    },
    REJECTED: {
      text: "Rejected",
      dot: "bg-slate-400",
      cls: "border-slate-200 bg-slate-100 text-slate-600",
    },
  };
  const item = map[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
        item.cls,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", item.dot)} />
      {item.text}
    </span>
  );
}

export function InvoicesPreview() {
  const [activeFilter, setActiveFilter] = useState<FilterKey>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [supplierFilter, setSupplierFilter] = useState("ALL");
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const suppliers = useMemo(
    () => Array.from(new Set(PREVIEW_INVOICES.map((i) => i.supplierName))),
    [],
  );

  const counts = useMemo(() => {
    return {
      ALL: PREVIEW_INVOICES.length,
      PENDING_REVIEW: PREVIEW_INVOICES.filter((i) => i.status === "PENDING_REVIEW").length,
      PROCESSING: PREVIEW_INVOICES.filter((i) => i.status === "SCANNING" || i.status === "QUEUED")
        .length,
      POSTED: PREVIEW_INVOICES.filter((i) => i.status === "POSTED").length,
      SCAN_FAILED: PREVIEW_INVOICES.filter((i) => i.status === "SCAN_FAILED").length,
      REJECTED: PREVIEW_INVOICES.filter((i) => i.status === "REJECTED").length,
    };
  }, []);

  const filteredRows = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return PREVIEW_INVOICES.filter((row) => {
      if (activeFilter === "PROCESSING") {
        if (row.status !== "SCANNING" && row.status !== "QUEUED") return false;
      } else if (activeFilter !== "ALL" && row.status !== activeFilter) {
        return false;
      }
      if (supplierFilter !== "ALL" && row.supplierName !== supplierFilter) {
        return false;
      }
      if (!q) return true;
      return (
        row.id.toLowerCase().includes(q) ||
        row.invoiceNumber.toLowerCase().includes(q) ||
        row.supplierName.toLowerCase().includes(q)
      );
    });
  }, [activeFilter, searchQuery, supplierFilter]);

  return (
    <PreviewShell
      title="Invoices"
      subtitle="Upload JPEG or PNG wholesale bills, monitor Gemini extraction, and verify rows before posting."
      actions={
        <div className="flex items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-[12px] text-slate-600">
            <MessageSquare className="h-3.5 w-3.5 text-slate-400" />
            Telegram intake: Optional
          </span>
          <Button
            className="h-9 bg-[#14532D] px-3.5 text-xs hover:bg-[#166534]"
            onClick={() =>
              setActionMessage(
                "Preview mode only — web invoice upload will enqueue AI scanning in Phase 3.",
              )
            }
          >
            <Upload className="h-3.5 w-3.5" />
            Upload Invoice
          </Button>
        </div>
      }
    >
      {actionMessage && (
        <div
          role="status"
          className="mb-4 flex items-center justify-between rounded-md border border-emerald-200 bg-[#F0FDF4] px-4 py-2 text-xs text-[#14532D]"
        >
          <span>{actionMessage}</span>
          <button
            type="button"
            onClick={() => setActionMessage(null)}
            className="font-medium underline"
          >
            Dismiss
          </button>
        </div>
      )}
      <div className="rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        {/* Filter Tabs + Search Row */}
        <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-1.5">
            {FILTER_TABS.map((tab) => {
              const active = activeFilter === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setActiveFilter(tab.key)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    active
                      ? "bg-[#F0FDF4] text-[#14532D]"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                  )}
                >
                  <span>{tab.label}</span>
                  <span
                    className={cn(
                      "rounded-full px-1.5 py-0.2 font-mono text-[10px]",
                      active ? "bg-[#DCFCE7] text-[#14532D]" : "bg-slate-100 text-slate-500",
                    )}
                  >
                    {counts[tab.key]}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search invoice # or supplier..."
                className="h-9 pl-8 text-xs"
              />
            </div>

            <select
              aria-label="Filter by supplier"
              value={supplierFilter}
              onChange={(e) => setSupplierFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="ALL">All Suppliers</option>
              {suppliers.map((sup) => (
                <option key={sup} value={sup}>
                  {sup}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Clean SaaS Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                <th className="px-5 py-3">Invoice Ref</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Invoice Date</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3 text-right">Line Items</th>
                <th className="px-4 py-3 text-right">Total (INR)</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredRows.map((row) => (
                <tr key={row.id} className="transition-colors hover:bg-slate-50/70">
                  <td className="px-5 py-3.5">
                    <div className="font-mono text-[12px] font-medium text-slate-900">
                      {row.invoiceNumber}
                    </div>
                    <div className="font-mono text-[11px] text-slate-400">{row.id}</div>
                  </td>
                  <td className="px-4 py-3.5 font-medium text-slate-900">{row.supplierName}</td>
                  <td className="px-4 py-3.5 text-[12px] text-slate-600">{row.invoiceDate}</td>
                  <td className="px-4 py-3.5">
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500">
                      {row.source === "WEB" ? (
                        <Globe className="h-3 w-3 text-slate-400" />
                      ) : (
                        <MessageSquare className="h-3 w-3 text-slate-400" />
                      )}
                      {row.source === "WEB" ? "Web Upload" : "Telegram"}
                    </span>
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono text-[12px] tabular-nums text-slate-600">
                    {row.lineCount > 0 ? `${row.lineCount} rows` : "—"}
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono font-medium tabular-nums text-slate-900">
                    {row.totalInr === "—" ? "—" : `₹${row.totalInr}`}
                  </td>
                  <td className="px-4 py-3.5">
                    <StatusPill status={row.status} />
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    {row.status === "PENDING_REVIEW" ? (
                      <Link
                        to="/preview/review"
                        className="inline-flex h-7 items-center rounded-md bg-[#14532D] px-2.5 text-xs font-medium text-white hover:bg-[#166534]"
                      >
                        Review
                      </Link>
                    ) : row.status === "SCAN_FAILED" ? (
                      <button
                        type="button"
                        onClick={() =>
                          setActionMessage(
                            `Preview simulation: re-queued ${row.id} for Gemini extraction (no database changes).`,
                          )
                        }
                        className="inline-flex h-7 items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <RotateCw className="h-3 w-3" />
                        Retry
                      </button>
                    ) : (
                      <Link
                        to="/preview/review"
                        className="inline-flex h-7 items-center rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        View
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
              {filteredRows.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-5 py-10 text-center text-sm text-slate-500">
                    <p>No invoices match your current filter criteria.</p>
                    <button
                      type="button"
                      onClick={() => {
                        setActiveFilter("ALL");
                        setSearchQuery("");
                        setSupplierFilter("ALL");
                      }}
                      className="mt-2 text-xs font-medium text-[#14532D] hover:underline"
                    >
                      Reset filters
                    </button>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Footer Pagination Summary */}
        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <span>
            Showing <strong className="font-medium text-slate-800">{filteredRows.length}</strong> of{" "}
            {PREVIEW_INVOICES.length} sample invoices
          </span>
          <div className="flex items-center gap-1.5">
            <Button variant="outline" className="h-7 px-2.5 text-xs" disabled>
              Previous
            </Button>
            <Button variant="outline" className="h-7 px-2.5 text-xs" disabled>
              Next
            </Button>
          </div>
        </div>
      </div>
    </PreviewShell>
  );
}
