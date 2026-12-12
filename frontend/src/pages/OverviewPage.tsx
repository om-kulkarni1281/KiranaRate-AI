import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowUpRight,
  Building2,
  ChevronDown,
  ChevronUp,
  FileText,
  TrendingUp,
} from "lucide-react";
import { intelligenceApi, invoicesApi } from "@/lib/api";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { KpiStrip, type KpiMetricItem } from "@/components/ui/kpi-strip";
import { KpiSkeletonStrip } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/ui/page-header";
import { InvoiceStatusBadge } from "@/components/invoices/InvoiceStatusBadge";

function QuotaProgressBar({
  label,
  used,
  limit,
  unitSuffix = "",
}: {
  label: string;
  used: number;
  limit: number | null;
  unitSuffix?: string;
}) {
  const pct = limit && limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const barTone =
    pct >= 95 ? "bg-rose-600" : pct >= 80 ? "bg-amber-500" : "bg-[#14532D]";

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-slate-600">{label}</span>
        <span className="font-mono font-semibold text-slate-900">
          {used}
          {unitSuffix} / {limit !== null ? `${limit}${unitSuffix}` : "Unlimited"}
        </span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full rounded-full transition-all ${barTone}`}
          style={{ width: limit !== null ? `${pct}%` : "18%" }}
        />
      </div>
    </div>
  );
}

export function OverviewPage() {
  const [forecastExpanded, setForecastExpanded] = useState(false);

  const overviewQuery = useQuery({
    queryKey: ["dashboard-overview", 30],
    queryFn: () => intelligenceApi.getOverview(30),
  });

  const invoicesQuery = useQuery({
    queryKey: ["invoices", "overview"],
    queryFn: () => invoicesApi.list({ limit: 5 }),
  });

  const forecastQuery = useQuery({
    queryKey: ["intelligence-forecast", 30, 30],
    queryFn: () => intelligenceApi.getForecast(30, 30),
  });

  const usageQuery = useQuery({
    queryKey: ["dashboard-usage"],
    queryFn: () => intelligenceApi.getUsage(),
  });

  const digestQuery = useQuery({
    queryKey: ["intelligence-weekly-digest"],
    queryFn: () => intelligenceApi.getWeeklyDigest(),
  });

  const ov = overviewQuery.data;
  const usage = usageQuery.data;
  const digest = digestQuery.data;
  const fc = forecastQuery.data;
  const recentItems = invoicesQuery.data?.items ?? [];

  const kpis: KpiMetricItem[] = [
    {
      label: "Total Verified Purchases",
      value: formatInrFromPaise(ov?.total_verified_purchases_paise ?? 0),
      subtext: `${ov?.total_verified_purchases_count ?? 0} ledger entries in last 30d`,
      tag: `${ov?.posted_invoices_count ?? 0} posted`,
      tagTone: "positive",
    },
    {
      label: "Invoices Processed",
      value: String(ov?.total_invoices_processed ?? 0),
      subtext: `${ov?.pending_review_invoices ?? 0} awaiting human verification`,
      tag: (ov?.pending_review_invoices ?? 0) > 0 ? "Needs review" : "Queue clear",
      tagTone: (ov?.pending_review_invoices ?? 0) > 0 ? "warning" : "positive",
    },
    {
      label: "Active Suppliers",
      value: String(ov?.active_suppliers_count ?? 0),
      subtext: `${ov?.tracked_products_count ?? 0} tracked canonical SKUs`,
      tag: "Directory",
      tagTone: "neutral",
    },
    {
      label: "Price Rate Differences",
      value: String(ov?.meaningful_price_differences.length ?? 0),
      subtext: "Verified historical spreads ≥ 2%",
      tag: "Historical",
      tagTone: (ov?.meaningful_price_differences.length ?? 0) > 0 ? "warning" : "neutral",
    },
  ];

  const trendData = (ov?.spend_trend ?? []).map((pt) => ({
    day: formatShortDate(pt.date),
    spend: Number((pt.spend_paise / 100).toFixed(2)),
    purchases: pt.purchase_count,
  }));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Overview"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {(ov?.pending_review_invoices ?? 0) > 0 && (
              <Link
                to="/invoices?status=PENDING_REVIEW"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#14532D] px-3 text-xs font-medium text-white transition-colors hover:bg-[#114224]"
              >
                Review Pending ({ov?.pending_review_invoices})
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            )}
            <StatusBadge tone="success" withDot>
              Ledger Synchronized
            </StatusBadge>
          </div>
        }
      />

      {overviewQuery.isLoading ? <KpiSkeletonStrip /> : <KpiStrip items={kpis} />}

      {/* Primary Analytics: Purchase Trends + Price Differences */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader>
            <div>
              <CardTitle>Verified Purchase Trends</CardTitle>
              <CardDescription>
                Daily ledger spend across approved and posted supplier invoices (INR)
              </CardDescription>
            </div>
            <span className="font-mono text-xs text-slate-500">
              {ov?.total_verified_purchases_count ?? 0} entries ·{" "}
              {formatInrFromPaise(ov?.total_verified_purchases_paise ?? 0)}
            </span>
          </CardHeader>
          <CardContent>
            {trendData.length === 0 ? (
              <EmptyState
                icon={TrendingUp}
                title="No verified purchases in the last 30 days"
                description="Verified and posted invoices populate daily spend trends here."
                action={
                  <Link
                    to="/invoices"
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
                  >
                    Go to Invoices <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                }
              />
            ) : (
              <div className="h-[240px] w-full min-w-0">
                <ResponsiveContainer width="100%" height={240} minWidth={0}>
                  <AreaChart data={trendData} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                    <defs>
                      <linearGradient id="overviewSpendGrad" x1="0" y1="0" x2="0" y2="1">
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
                      tickFormatter={(v: number) => `₹${v}`}
                    />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "8px",
                        border: "1px solid #E2E8F0",
                        fontSize: "12px",
                      }}
                      formatter={(value: number) => [
                        `₹${value.toLocaleString("en-IN")}`,
                        "Verified Spend",
                      ]}
                    />
                    <Area
                      type="monotone"
                      dataKey="spend"
                      stroke="#14532D"
                      strokeWidth={2}
                      fill="url(#overviewSpendGrad)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="flex flex-col lg:col-span-4">
          <CardHeader>
            <div>
              <CardTitle>Meaningful Rate Differences</CardTitle>
              <CardDescription>Verified cross-supplier spreads</CardDescription>
            </div>
            <Link
              to="/intelligence"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
            >
              Inspect <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <div className="flex-1">
            {(ov?.meaningful_price_differences.length ?? 0) === 0 ? (
              <CardContent>
                <EmptyState
                  icon={AlertTriangle}
                  title="No significant rate gaps"
                  description="Price differences appear when multiple suppliers bill the same SKU at different historical rates."
                />
              </CardContent>
            ) : (
              <div className="divide-y divide-slate-100">
                {ov?.meaningful_price_differences.map((diff) => (
                  <div key={diff.product_id} className="px-5 py-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-[13px] font-medium text-slate-900">
                          {diff.product_name}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {diff.pack_size_label} · {formatShortDate(diff.latest_purchase_date)}
                        </p>
                      </div>
                      <span className="rounded bg-amber-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-amber-800">
                        +{diff.pct_diff}%
                      </span>
                    </div>
                    <div className="mt-1.5 flex items-center justify-between text-[12px]">
                      <span className="text-slate-600">
                        High{" "}
                        <span className="font-mono text-slate-900">
                          {formatInrFromPaise(diff.high_rate_paise)}
                        </span>{" "}
                        vs Best{" "}
                        <span className="font-mono font-semibold text-[#14532D]">
                          {formatInrFromPaise(diff.low_rate_paise)}
                        </span>
                      </span>
                      <span className="truncate text-[11px] text-slate-500">
                        {diff.low_supplier_name}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="border-t border-slate-100 px-5 py-2.5 text-[11px] text-slate-500">
            Historical invoice rates only — confirm live distributor quotes before ordering.
          </div>
        </Card>
      </section>

      {/* Operational Action Row: Recent Invoices + Supplier Insights */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <div>
              <CardTitle>Recent Invoices</CardTitle>
              <CardDescription>Latest bills awaiting review or posted to ledger</CardDescription>
            </div>
            <Link
              to="/invoices"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
            >
              View all <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <DataTableContainer>
            <thead>
              <DataTableHeaderRow>
                <th className="px-5 py-2.5">Invoice</th>
                <th className="px-4 py-2.5">Supplier</th>
                <th className="px-4 py-2.5">Date</th>
                <th className="px-4 py-2.5 text-right">Total</th>
                <th className="px-5 py-2.5">Status</th>
              </DataTableHeaderRow>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recentItems.length === 0 ? (
                <tr>
                  <td colSpan={5}>
                    <EmptyState
                      icon={FileText}
                      title="No invoices uploaded"
                      description="Uploaded wholesale bills appear here with verification status."
                    />
                  </td>
                </tr>
              ) : (
                recentItems.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-2.5 font-mono text-[12px] font-medium text-slate-800">
                      <Link
                        to={`/invoices/${inv.id}`}
                        className="hover:text-[#14532D] hover:underline"
                      >
                        {inv.invoice_number ?? inv.invoice_uid}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 font-medium text-slate-900">
                      {inv.supplier_name ?? inv.extracted_supplier_name ?? "—"}
                    </td>
                    <td className="px-4 py-2.5 text-[12px] text-slate-500">
                      {formatShortDate(inv.invoice_date)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-900">
                      {inv.total_paise !== null ? formatInrFromPaise(inv.total_paise) : "—"}
                    </td>
                    <td className="px-5 py-2.5">
                      <InvoiceStatusBadge status={inv.status} />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </DataTableContainer>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <div>
              <CardTitle>Supplier Insights</CardTitle>
              <CardDescription>Verified spend and lowest historical rate wins</CardDescription>
            </div>
            <Link
              to="/suppliers"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
            >
              View all <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          {(ov?.supplier_insights.length ?? 0) === 0 ? (
            <CardContent>
              <EmptyState
                icon={Building2}
                title="No supplier insights yet"
                description="Verified invoices populate supplier spend and best-rate counts."
              />
            </CardContent>
          ) : (
            <div className="divide-y divide-slate-100">
              {ov?.supplier_insights.map((sup) => (
                <div
                  key={sup.supplier_id}
                  className="flex items-center justify-between gap-4 px-5 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-medium text-slate-900">
                      {sup.supplier_name}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {sup.verified_invoices_count} bill(s) ·{" "}
                      {formatInrFromPaise(sup.total_spend_paise)} verified
                    </p>
                  </div>
                  <div className="shrink-0 text-right">
                    <div className="font-mono text-[12px] font-semibold text-[#14532D]">
                      {sup.best_rate_wins} best-rate
                    </div>
                    <div className="text-[11px] text-slate-500">
                      across {sup.compared_products_count} compared SKUs
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </section>

      {/* Secondary Row: Compact Weekly Business Digest + Plan & Monthly Quota */}
      {(digest || (usage && usage.store_id !== null)) && (
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {digest && (
            <Card className={usage && usage.store_id !== null ? "lg:col-span-6" : "lg:col-span-12"}>
              <CardHeader className="pb-3">
                <div>
                  <CardTitle className="text-sm font-semibold">
                    Weekly Business Digest ({digest.period_start} – {digest.period_end})
                  </CardTitle>
                  <CardDescription className="text-xs">{digest.disclaimer}</CardDescription>
                </div>
                {fc && fc.historical_spend_paise > 0 && (
                  <button
                    type="button"
                    onClick={() => setForecastExpanded((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                  >
                    30d Forecast
                    {forecastExpanded ? (
                      <ChevronUp className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" />
                    )}
                  </button>
                )}
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  <div className="rounded-md border border-slate-200 p-2.5">
                    <div className="text-slate-500">7-Day Spend</div>
                    <div className="mt-1 font-mono font-semibold text-slate-900">
                      {formatInrFromPaise(digest.total_spend_paise)}
                    </div>
                  </div>
                  <div className="rounded-md border border-slate-200 p-2.5">
                    <div className="text-slate-500">Pending Review</div>
                    <div className="mt-1 font-mono font-semibold text-slate-900">
                      {digest.pending_review_invoices}
                    </div>
                  </div>
                  <div className="rounded-md border border-slate-200 p-2.5">
                    <div className="text-slate-500">Khata Outstanding</div>
                    <div className="mt-1 font-mono font-semibold text-slate-900">
                      {formatInrFromPaise(digest.outstanding_khata_paise)}
                    </div>
                  </div>
                  <div className="rounded-md border border-slate-200 p-2.5">
                    <div className="text-slate-500">Overdue Khata</div>
                    <div className="mt-1 font-mono font-semibold text-rose-700">
                      {formatInrFromPaise(digest.overdue_khata_paise)}
                    </div>
                  </div>
                </div>

                {forecastExpanded && fc && fc.historical_spend_paise > 0 && (
                  <div className="grid grid-cols-1 gap-2.5 border-t border-slate-100 pt-3 sm:grid-cols-3">
                    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
                      <p className="font-medium text-slate-500">30d Projected Spend</p>
                      <p className="mt-1 font-mono font-semibold text-[#14532D]">
                        {formatInrFromPaise(fc.projected_spend_paise)}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {formatInrFromPaise(fc.weekly_run_rate_paise)} / week
                      </p>
                    </div>
                    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
                      <p className="font-medium text-slate-500">Top Categories</p>
                      <div className="mt-1 space-y-0.5">
                        {(fc.top_categories ?? []).slice(0, 2).map((c) => (
                          <div key={c.category} className="flex justify-between gap-2">
                            <span className="truncate text-slate-700">{c.category}</span>
                            <span className="font-mono font-medium text-slate-900">
                              {formatInrFromPaise(c.spend_paise)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
                      <p className="font-medium text-slate-500">Restock Candidates</p>
                      <div className="mt-1 space-y-0.5">
                        {(fc.restock_candidates ?? []).slice(0, 2).map((r) => (
                          <div key={r.product_id} className="flex justify-between gap-2">
                            <span className="truncate text-slate-700">{r.product_name}</span>
                            <span className="shrink-0 font-mono text-slate-600">
                              ~{r.avg_cadence_days}d
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {usage && usage.store_id !== null && (
            <Card className={digest ? "lg:col-span-6" : "lg:col-span-12"}>
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-3">
                <div>
                  <CardTitle className="text-sm font-semibold">
                    Plan &amp; Monthly Quota ({usage.plan_name})
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Monthly invoice scans, staff seats, and storage usage
                  </CardDescription>
                </div>
                <StatusBadge tone={usage.status === "ACTIVE" ? "success" : "danger"}>
                  {usage.status}
                </StatusBadge>
              </CardHeader>
              <CardContent className="space-y-3">
                {usage.warning_80_pct && usage.warnings.length > 0 && (
                  <div className="rounded-md border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                    {usage.warnings.join(" ")}
                  </div>
                )}
                <QuotaProgressBar
                  label="Monthly Invoices"
                  used={usage.invoices_used}
                  limit={usage.monthly_invoice_limit}
                />
                <QuotaProgressBar
                  label="Staff Seats"
                  used={usage.staff_used}
                  limit={usage.max_staff_users}
                />
                <QuotaProgressBar
                  label="Invoice Storage"
                  used={usage.storage_used_mb}
                  limit={usage.storage_limit_mb}
                  unitSuffix=" MB"
                />
              </CardContent>
            </Card>
          )}
        </section>
      )}
    </div>
  );
}
