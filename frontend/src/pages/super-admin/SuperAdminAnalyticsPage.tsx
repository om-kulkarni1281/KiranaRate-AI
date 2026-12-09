import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { superAdminApi } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { KpiStrip } from "@/components/ui/kpi-strip";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/badge";

const RANGE_OPTIONS = [
  { key: "7d", label: "Last 7 days" },
  { key: "30d", label: "Last 30 days" },
  { key: "90d", label: "Last 90 days" },
  { key: "custom", label: "Custom" },
] as const;

const STATUS_COLORS: Record<string, string> = {
  POSTED: "#059669",
  APPROVED: "#10B981",
  PENDING_REVIEW: "#F59E0B",
  QUEUED: "#64748B",
  SCANNING: "#3B82F6",
  SCAN_FAILED: "#E11D48",
  REJECTED: "#94A3B8",
};

export function SuperAdminAnalyticsPage() {
  const [rangeKey, setRangeKey] = useState<string>("30d");
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");

  const queryReady = rangeKey !== "custom" || (Boolean(startDate) && Boolean(endDate));
  const analyticsQuery = useQuery({
    queryKey: ["super-admin", "analytics", rangeKey, startDate, endDate],
    queryFn: () =>
      superAdminApi.getAnalytics({
        range: rangeKey,
        start_date: rangeKey === "custom" ? startDate : undefined,
        end_date: rangeKey === "custom" ? endDate : undefined,
      }),
    enabled: queryReady,
  });

  const data = analyticsQuery.data;

  const statusChartData = data
    ? Object.entries(data.invoice_status_distribution)
        .filter(([, value]) => value > 0)
        .map(([name, value]) => ({ name, value }))
    : [];

  const shopActivePie = data
    ? [
        { name: "Active Shops", value: data.active_shops, color: "#059669" },
        { name: "Inactive Shops", value: data.inactive_shops, color: "#E11D48" },
      ].filter((d) => d.value > 0)
    : [];

  return (
    <div>
      <PageHeader
        title="Advanced Analytics"
        subtitle="Platform-wide shop growth, invoice throughput, and tenant usage trends."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {RANGE_OPTIONS.map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => setRangeKey(opt.key)}
                className={`rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                  rangeKey === opt.key
                    ? "border-[#14532D]/30 bg-[#F0FDF4] text-[#14532D]"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        }
      />

      {rangeKey === "custom" && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
          <span className="text-xs font-medium text-slate-600">Custom Range:</span>
          <Input
            type="date"
            aria-label="Start date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="h-8 w-40 text-xs"
          />
          <span className="text-xs text-slate-400">to</span>
          <Input
            type="date"
            aria-label="End date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="h-8 w-40 text-xs"
          />
          {!queryReady && (
            <span className="text-xs text-amber-700">Select both start and end dates.</span>
          )}
        </div>
      )}

      {!queryReady ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-xs text-slate-500">
          Select both a start date and an end date above to view custom range analytics.
        </div>
      ) : analyticsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg border border-slate-200 bg-white" />
          ))}
        </div>
      ) : analyticsQuery.isError || !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load platform analytics.
        </div>
      ) : (
        <div className="space-y-6">
          <KpiStrip
            items={[
              {
                label: "Registered Shops",
                value: String(data.total_shops),
                subtext: `${data.active_shops} active · ${data.inactive_shops} inactive`,
              },
              {
                label: "New Registrations",
                value: String(data.new_registrations_in_range),
                subtext: `Today ${data.registrations_today} · 7d ${data.registrations_7d} · 30d ${data.registrations_30d}`,
                tag:
                  data.shop_growth_pct !== null
                    ? `${data.shop_growth_pct >= 0 ? "+" : ""}${data.shop_growth_pct}% vs prior`
                    : undefined,
                tagTone:
                  data.shop_growth_pct !== null && data.shop_growth_pct >= 0 ? "positive" : "warning",
              },
              {
                label: "Invoices in Range",
                value: String(data.invoices_in_range),
                subtext: `${data.successful_invoices_in_range} ok · ${data.pending_invoices_in_range} pending · ${data.failed_invoices_in_range} failed`,
                tag:
                  data.invoice_growth_pct !== null
                    ? `${data.invoice_growth_pct >= 0 ? "+" : ""}${data.invoice_growth_pct}% vs prior`
                    : undefined,
                tagTone:
                  data.invoice_growth_pct !== null && data.invoice_growth_pct >= 0
                    ? "positive"
                    : "warning",
              },
              {
                label: "Users & Catalogue",
                value: `${data.total_shop_owners} / ${data.total_staff}`,
                subtext: `Owners / Staff · ${data.total_products} SKUs · ${data.total_suppliers} suppliers`,
              },
            ]}
          />

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Invoice Processing Trends</CardTitle>
                <CardDescription className="text-xs">
                  Daily succeeded vs failed invoices ({data.start_date} to {data.end_date})
                </CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {data.daily_trends.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No trend data in selected window.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.daily_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={20} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="invoices_succeeded"
                        name="Succeeded"
                        stroke="#059669"
                        fill="#10B981"
                        fillOpacity={0.2}
                      />
                      <Area
                        type="monotone"
                        dataKey="invoices_failed"
                        name="Failed"
                        stroke="#E11D48"
                        fill="#F43F5E"
                        fillOpacity={0.2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Shop Registration Growth</CardTitle>
                <CardDescription className="text-xs">
                  Daily new shop signups across the selected window
                </CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.daily_trends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={20} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="new_shops" name="New Shops" fill="#0F172A" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Active vs Inactive Shops</CardTitle>
                <CardDescription className="text-xs">Current tenant activation split</CardDescription>
              </CardHeader>
              <CardContent className="h-56">
                {shopActivePie.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No shops registered yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={shopActivePie} dataKey="value" nameKey="name" innerRadius={45} outerRadius={75}>
                        {shopActivePie.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Invoice Status Distribution (In Range)</CardTitle>
                <CardDescription className="text-xs">
                  Breakdown by workflow status across {data.invoices_in_range} invoices
                </CardDescription>
              </CardHeader>
              <CardContent className="h-56">
                {statusChartData.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No invoices in the selected range.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={statusChartData} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10 }} />
                      <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="value" name="Invoices" radius={[0, 3, 3, 0]}>
                        {statusChartData.map((item) => (
                          <Cell key={item.name} fill={STATUS_COLORS[item.name] || "#475569"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Shop-wise Usage Comparison</CardTitle>
              <CardDescription className="text-xs">
                Top shops ranked by invoice volume in range ({data.start_date} – {data.end_date})
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {data.shop_usage_comparison.length === 0 ? (
                <p className="text-xs text-slate-500">No shop usage records found.</p>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-4">Shop</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2 pr-4 text-right">Invoices</th>
                      <th className="py-2 pr-4 text-right">Posted</th>
                      <th className="py-2 pr-4 text-right">Failed</th>
                      <th className="py-2 text-right">SKUs</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.shop_usage_comparison.map((s) => (
                      <tr key={s.shop_id}>
                        <td className="py-2 pr-4 font-medium text-slate-900">{s.shop_name}</td>
                        <td className="py-2 pr-4">
                          <StatusBadge tone={s.is_active ? "success" : "danger"}>
                            {s.is_active ? "Active" : "Inactive"}
                          </StatusBadge>
                        </td>
                        <td className="py-2 pr-4 text-right font-mono">{s.invoice_count}</td>
                        <td className="py-2 pr-4 text-right font-mono text-emerald-700">{s.posted_count}</td>
                        <td className="py-2 pr-4 text-right font-mono text-rose-700">{s.failed_count}</td>
                        <td className="py-2 text-right font-mono">{s.product_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
