import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Info, ShieldCheck } from "lucide-react";
import { superAdminApi } from "@/lib/api";
import { formatInrFromPaise } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { KpiStrip } from "@/components/ui/kpi-strip";
import { PageHeader } from "@/components/ui/page-header";

export function SuperAdminBusinessIntelPage() {
  const biQuery = useQuery({
    queryKey: ["super-admin", "business-intelligence"],
    queryFn: superAdminApi.getBusinessIntelligence,
  });
  const aiIntelQuery = useQuery({
    queryKey: ["super-admin", "ai-intelligence"],
    queryFn: superAdminApi.getAiIntelligence,
  });

  const data = biQuery.data;
  const aiIntel = aiIntelQuery.data;

  return (
    <div>
      <PageHeader
        title="Business Intelligence & Operations"
        subtitle="Aggregated, anonymized product demand, supplier variation, shop engagement, and operational insights."
      />

      {biQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg border border-slate-200 bg-white" />
          ))}
        </div>
      ) : biQuery.isError || !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load business intelligence.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-3 md:grid-cols-2">
            <div className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-600">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <span>{data.privacy_note}</span>
            </div>
            <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50/60 p-3 text-xs text-amber-900">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
              <span>{data.price_disclaimer}</span>
            </div>
          </div>

          <KpiStrip
            items={[
              {
                label: "Telegram Adoption",
                value: `${data.onboarding_metrics.telegram_adoption_pct}%`,
                subtext: `${data.onboarding_metrics.telegram_linked_shops} of ${data.onboarding_metrics.total_shops} shops linked`,
              },
              {
                label: "Invoice Line Items",
                value: String(data.onboarding_metrics.total_invoice_lines),
                subtext: `${data.onboarding_metrics.unmapped_invoice_lines} unmapped lines`,
              },
              {
                label: "Tracked Top SKUs",
                value: String(data.top_products.length),
                subtext: "Most frequently purchased across shops",
              },
              {
                label: "Top Suppliers",
                value: String(data.top_suppliers.length),
                subtext: "Aggregated supplier activity",
              },
            ]}
          />

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-sm font-semibold">AI &amp; Data-Grounded Recommendations</CardTitle>
                <CardDescription className="text-xs">
                  Derived from actual extraction logs, SKU mapping coverage, and 14-day shop cohorts
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.recommendations.map((rec) => (
                  <div key={rec.id} className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <StatusBadge
                          tone={
                            rec.severity === "ATTENTION"
                              ? "warning"
                              : rec.severity === "OPPORTUNITY"
                                ? "success"
                                : "neutral"
                          }
                        >
                          {rec.category}
                        </StatusBadge>
                        <span className="text-xs font-semibold text-slate-900">{rec.title}</span>
                      </div>
                      <span className="font-mono text-[11px] text-slate-500">{rec.metric_context}</span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-600">{rec.summary}</p>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Product Category Distribution</CardTitle>
                <CardDescription className="text-xs">SKUs vs posted purchases</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {data.category_distribution.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No categories recorded yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.category_distribution} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10 }} />
                      <YAxis type="category" dataKey="category" width={95} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="purchase_count" name="Purchases" fill="#059669" radius={[0, 3, 3, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Most Purchased Products (Cross-Shop)</CardTitle>
              <CardDescription className="text-xs">
                Historical unit rates are aggregated from posted purchase records only
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {data.top_products.length === 0 ? (
                <p className="text-xs text-slate-500">No posted product purchases yet.</p>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-4">Product</th>
                      <th className="py-2 pr-4">Category</th>
                      <th className="py-2 pr-4 text-right">Shops</th>
                      <th className="py-2 pr-4 text-right">Purchases</th>
                      <th className="py-2 pr-4 text-right">Hist. Min</th>
                      <th className="py-2 pr-4 text-right">Hist. Avg</th>
                      <th className="py-2 pr-4 text-right">Hist. Max</th>
                      <th className="py-2 text-right">Spread</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.top_products.map((p, idx) => (
                      <tr key={`${p.product_name}-${idx}`}>
                        <td className="py-2 pr-4 font-medium text-slate-900">
                          {p.product_name}{" "}
                          <span className="text-[11px] text-slate-400">({p.canonical_unit_key})</span>
                        </td>
                        <td className="py-2 pr-4 text-slate-600">{p.category || "Uncategorized"}</td>
                        <td className="py-2 pr-4 text-right font-mono">{p.shop_count}</td>
                        <td className="py-2 pr-4 text-right font-mono">{p.purchase_count}</td>
                        <td className="py-2 pr-4 text-right font-mono">{formatInrFromPaise(p.min_historical_rate_paise)}</td>
                        <td className="py-2 pr-4 text-right font-mono">{formatInrFromPaise(p.avg_historical_rate_paise)}</td>
                        <td className="py-2 pr-4 text-right font-mono">{formatInrFromPaise(p.max_historical_rate_paise)}</td>
                        <td className="py-2 text-right font-mono">
                          {p.price_movement_pct !== null ? `${p.price_movement_pct}%` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Supplier Intelligence (Aggregated)</CardTitle>
                <CardDescription className="text-xs">
                  Most frequently used suppliers and historical rate variation
                </CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                {data.top_suppliers.length === 0 ? (
                  <p className="text-xs text-slate-500">No supplier purchase history yet.</p>
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-4">Supplier</th>
                        <th className="py-2 pr-4 text-right">Shops</th>
                        <th className="py-2 pr-4 text-right">Invoices</th>
                        <th className="py-2 pr-4 text-right">Purchases</th>
                        <th className="py-2 text-right">Hist. Variation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.top_suppliers.map((s) => (
                        <tr key={s.supplier_label}>
                          <td className="py-2 pr-4 font-medium text-slate-900">{s.supplier_label}</td>
                          <td className="py-2 pr-4 text-right font-mono">{s.shop_count}</td>
                          <td className="py-2 pr-4 text-right font-mono">{s.invoice_count}</td>
                          <td className="py-2 pr-4 text-right font-mono">{s.purchase_count}</td>
                          <td className="py-2 text-right font-mono">
                            {s.avg_price_variation_pct !== null ? `${s.avg_price_variation_pct}%` : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Anonymized Shop Engagement</CardTitle>
                <CardDescription className="text-xs">
                  Recent 14-day vs prior 14-day invoice trend (anonymized shop IDs)
                </CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                {data.shop_engagement.length === 0 ? (
                  <p className="text-xs text-slate-500">No shops registered yet.</p>
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Shop Ref</th>
                        <th className="py-2 pr-3 text-right">14d / Prior</th>
                        <th className="py-2 pr-3 text-right">Posted %</th>
                        <th className="py-2 text-right">Trend</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.shop_engagement.map((sh) => (
                        <tr key={sh.shop_ref}>
                          <td className="py-2 pr-3 font-mono font-medium text-slate-800">{sh.shop_ref}</td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {sh.invoices_recent_14d} / {sh.invoices_prev_14d}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">{sh.posted_rate_pct}%</td>
                          <td className="py-2 text-right">
                            <StatusBadge
                              tone={
                                sh.trend === "GROWING"
                                  ? "success"
                                  : sh.trend === "DECLINING"
                                    ? "warning"
                                    : sh.trend === "INACTIVE"
                                      ? "danger"
                                      : "neutral"
                              }
                            >
                              {sh.trend}
                            </StatusBadge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-sm font-semibold">
                    AI Extraction Accuracy &amp; Supplier Telemetry
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Field-level accuracy measured from shop owner review corrections on posted invoices
                  </CardDescription>
                </div>
                {aiIntel && aiIntel.overall_accuracy_pct !== null && (
                  <StatusBadge tone={aiIntel.overall_accuracy_pct >= 85 ? "success" : "warning"}>
                    Overall: {aiIntel.overall_accuracy_pct}% ({aiIntel.invoices_tracked} bills)
                  </StatusBadge>
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {!aiIntel || aiIntel.invoices_tracked === 0 ? (
                <p className="text-xs text-slate-500">
                  No approved invoice correction telemetry recorded yet. Accuracy appears once invoices are reviewed and posted.
                </p>
              ) : (
                <>
                  <div className="grid gap-3 sm:grid-cols-5">
                    {aiIntel.field_accuracy.map((f) => (
                      <div key={f.field} className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5">
                        <div className="font-mono text-[11px] text-slate-500">{f.field}</div>
                        <div className="mt-1 font-mono text-base font-semibold text-slate-900">
                          {f.accuracy_pct}%
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {f.corrected_count} edits / {f.total_invoices}
                        </div>
                      </div>
                    ))}
                  </div>

                  {aiIntel.supplier_accuracy.length > 0 && (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                          <tr>
                            <th className="py-2 pr-3">Supplier</th>
                            <th className="py-2 pr-3 text-right">Bills</th>
                            <th className="py-2 pr-3 text-right">Avg Lines</th>
                            <th className="py-2 pr-3 text-right">Accuracy</th>
                            <th className="py-2">Most Edited Field</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {aiIntel.supplier_accuracy.map((s) => (
                            <tr key={s.supplier_label}>
                              <td className="py-2 pr-3 font-medium text-slate-900">{s.supplier_label}</td>
                              <td className="py-2 pr-3 text-right font-mono">{s.invoices_tracked}</td>
                              <td className="py-2 pr-3 text-right font-mono">{s.avg_lines_per_invoice}</td>
                              <td className="py-2 pr-3 text-right font-mono">{s.avg_accuracy_pct}%</td>
                              <td className="py-2 font-mono text-[11px] text-slate-600">
                                {s.most_corrected_field || "None (100% exact)"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
