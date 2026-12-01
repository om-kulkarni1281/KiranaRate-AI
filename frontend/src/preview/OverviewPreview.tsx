import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowUpRight, Calendar } from "lucide-react";
import { cn } from "@/lib/utils";
import { PreviewShell } from "@/preview/PreviewShell";
import {
  OVERVIEW_KPIS,
  PREVIEW_ALERTS,
  PREVIEW_INVOICES,
  SPEND_TREND_DATA,
  SUPPLIER_INSIGHTS,
  type PreviewInvoiceRow,
} from "@/preview/mockData";

function StatusBadge({ status }: { status: PreviewInvoiceRow["status"] }) {
  const styles: Record<PreviewInvoiceRow["status"], { label: string; dot: string; pill: string }> = {
    PENDING_REVIEW: {
      label: "Needs Review",
      dot: "bg-amber-500",
      pill: "border-amber-200 bg-amber-50 text-amber-800",
    },
    POSTED: {
      label: "Posted",
      dot: "bg-[#166534]",
      pill: "border-emerald-200 bg-emerald-50 text-[#14532D]",
    },
    SCANNING: {
      label: "Scanning",
      dot: "bg-sky-500",
      pill: "border-sky-200 bg-sky-50 text-sky-800",
    },
    QUEUED: {
      label: "Queued",
      dot: "bg-slate-400",
      pill: "border-slate-200 bg-slate-50 text-slate-700",
    },
    SCAN_FAILED: {
      label: "Failed",
      dot: "bg-rose-500",
      pill: "border-rose-200 bg-rose-50 text-rose-800",
    },
    REJECTED: {
      label: "Rejected",
      dot: "bg-slate-400",
      pill: "border-slate-200 bg-slate-100 text-slate-600",
    },
  };
  const cfg = styles[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium",
        cfg.pill,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", cfg.dot)} />
      {cfg.label}
    </span>
  );
}

export function OverviewPreview() {
  return (
    <PreviewShell
      title="Overview"
      subtitle="Verified purchase performance, supplier rate gaps, and recent intake across the last 30 days."
      actions={
        <div className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600">
          <Calendar className="h-3.5 w-3.5 text-slate-400" />
          01 Nov – 01 Dec 2026
        </div>
      }
    >
      {/* 4 Clean Metric Cells (Linear/Vercel segmented strip) */}
      <section className="grid grid-cols-1 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4">
        {OVERVIEW_KPIS.map((kpi) => (
          <div key={kpi.label} className="p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] font-medium text-slate-500">{kpi.label}</span>
              {kpi.delta && (
                <span
                  className={cn(
                    "rounded px-1.5 py-0.5 font-mono text-[11px] font-medium",
                    kpi.deltaTone === "positive" && "bg-[#F0FDF4] text-[#14532D]",
                    kpi.deltaTone === "warning" && "bg-amber-50 text-amber-800",
                    kpi.deltaTone === "neutral" && "bg-slate-100 text-slate-600",
                  )}
                >
                  {kpi.delta}
                </span>
              )}
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold tracking-tight tabular-nums text-slate-900">
              {kpi.value}
            </div>
            <p className="mt-1 text-[12px] text-slate-500">{kpi.subtext}</p>
          </div>
        ))}
      </section>

      {/* Main Analytics + Price Alerts Row */}
      <section className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left 8 cols: Purchase Trends Chart */}
        <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-8">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-[14px] font-semibold text-slate-900">Verified Purchase Trends</h2>
              <p className="text-[12px] text-slate-500">
                Posted ledger spend (INR) across approved distributor invoices
              </p>
            </div>
            <span className="font-mono text-xs text-slate-500">38 invoices · ₹2,84,650</span>
          </div>

          <div className="h-[240px] w-full min-w-0">
            <ResponsiveContainer width="100%" height={240} minWidth={0}>
              <AreaChart data={SPEND_TREND_DATA} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <defs>
                  <linearGradient id="forestSpendGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#14532D" stopOpacity={0.14} />
                    <stop offset="100%" stopColor="#14532D" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#F1F5F9" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="day"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "#64748B", fontSize: 11 }}
                />
                <YAxis
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "#64748B", fontSize: 11 }}
                  tickFormatter={(v: number) => `₹${(v / 1000).toFixed(0)}k`}
                />
                <Tooltip
                  contentStyle={{
                    borderRadius: "8px",
                    border: "1px solid #E2E8F0",
                    fontSize: "12px",
                    boxShadow: "0 4px 12px rgba(15,23,42,0.06)",
                  }}
                  formatter={(value: number) => [`₹${value.toLocaleString("en-IN")}`, "Verified Spend"]}
                />
                <Area
                  type="monotone"
                  dataKey="spend"
                  stroke="#14532D"
                  strokeWidth={2}
                  fill="url(#forestSpendGradient)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Right 4 cols: Recent Price Alerts */}
        <div className="flex flex-col rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-4">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-[14px] font-semibold text-slate-900">Recent Price Alerts</h2>
              <p className="text-[12px] text-slate-500">Same-pack historical gaps ≥ 2%</p>
            </div>
            <span className="rounded-full bg-amber-50 px-2 py-0.5 font-mono text-[11px] font-medium text-amber-800">
              3 Open
            </span>
          </div>

          <div className="divide-y divide-slate-100">
            {PREVIEW_ALERTS.map((alert) => (
              <div key={alert.id} className="px-5 py-3.5 transition-colors hover:bg-slate-50/70">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[13px] font-medium text-slate-900">{alert.productName}</p>
                    <p className="text-[11px] text-slate-500">
                      {alert.packSize} · Paid {alert.paidDate}
                    </p>
                  </div>
                  <span className="rounded bg-rose-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-rose-700">
                    {alert.pctDiff}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between text-[12px]">
                  <span className="text-slate-600">
                    Paid <span className="font-mono font-medium text-slate-900">{alert.paidRateInr}</span>{" "}
                    vs <span className="font-mono font-semibold text-[#14532D]">{alert.cheaperRateInr}</span>
                  </span>
                  <span className="truncate text-[11px] text-slate-500">{alert.lowSupplier}</span>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-auto border-t border-slate-100 px-5 py-3 text-[11px] text-slate-500">
            Historical invoice rates only — verify live distributor quotes before ordering.
          </div>
        </div>
      </section>

      {/* Bottom Grid: Recent Invoices & Supplier Comparison */}
      <section className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left 7 cols: Recent Invoices */}
        <div className="rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-[14px] font-semibold text-slate-900">Recent Invoices</h2>
              <p className="text-[12px] text-slate-500">Latest bills awaiting review or posted to ledger</p>
            </div>
            <Link
              to="/preview/invoices"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
            >
              View all <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                  <th className="px-5 py-2.5">Invoice</th>
                  <th className="px-4 py-2.5">Supplier</th>
                  <th className="px-4 py-2.5">Date</th>
                  <th className="px-4 py-2.5 text-right">Total</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-5 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {PREVIEW_INVOICES.slice(0, 5).map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-mono text-[12px] font-medium text-slate-800">
                      {inv.invoiceNumber}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">{inv.supplierName}</td>
                    <td className="px-4 py-3 text-[12px] text-slate-500">{inv.invoiceDate}</td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums text-slate-900">
                      ₹{inv.totalInr}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.status} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to="/preview/review"
                        className="text-xs font-medium text-[#14532D] hover:underline"
                      >
                        {inv.status === "PENDING_REVIEW" ? "Review" : "Inspect"}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right 5 cols: Supplier Insights */}
        <div className="rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-5">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-[14px] font-semibold text-slate-900">Supplier Rate Insights</h2>
            <p className="text-[12px] text-slate-500">Lowest-price win share across identical SKUs</p>
          </div>

          <div className="divide-y divide-slate-100">
            {SUPPLIER_INSIGHTS.map((sup) => (
              <div key={sup.id} className="flex items-center justify-between gap-4 px-5 py-3.5">
                <div className="min-w-0">
                  <p className="truncate text-[13px] font-medium text-slate-900">{sup.name}</p>
                  <p className="text-[11px] text-slate-500">
                    {sup.invoicesCount} bills · {sup.totalSpendInr} verified
                  </p>
                </div>

                <div className="shrink-0 text-right">
                  <div className="font-mono text-[12px] font-semibold text-slate-900">
                    {sup.bestRateSharePct}% best-rate
                  </div>
                  <div
                    className={cn(
                      "text-[11px] font-medium",
                      sup.tone === "good" && "text-[#14532D]",
                      sup.tone === "warn" && "text-amber-700",
                      sup.tone === "neutral" && "text-slate-500",
                    )}
                  >
                    {sup.avgVarianceLabel}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>
    </PreviewShell>
  );
}
