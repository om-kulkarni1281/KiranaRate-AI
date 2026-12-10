import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle, ClipboardCheck, Copy, Download, FileText, Info, LineChart as LineChartIcon, Search, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { intelligenceApi } from "@/lib/api";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";

const SUPPLIER_COLORS = ["#14532D", "#0284C7", "#D97706", "#7C3AED", "#DC2626"];

export function PriceIntelligencePage() {
  const [lookbackDays, setLookbackDays] = useState(90);
  const [minGapPct, setMinGapPct] = useState(2);
  const [search, setSearch] = useState("");
  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [poModalOpen, setPoModalOpen] = useState(false);
  const [poQtyOverrides, setPoQtyOverrides] = useState<Record<string, number>>({});
  const [copiedSupplier, setCopiedSupplier] = useState<string | null>(null);

  const poQuery = useQuery({
    queryKey: ["intelligence", "purchase-orders", lookbackDays, minGapPct, search],
    queryFn: () =>
      intelligenceApi.listPurchaseOrders({
        lookbackDays,
        minGapPct,
        search: search || undefined,
      }),
    enabled: poModalOpen,
  });

  const listQuery = useQuery({
    queryKey: ["intelligence-products", lookbackDays, minGapPct, search],
    queryFn: () =>
      intelligenceApi.listComparisons({
        lookbackDays,
        minGapPct,
        search,
      }),
  });

  const items = listQuery.data?.items ?? [];

  useEffect(() => {
    if (items.length > 0 && (selectedProductId === null || !items.some((i) => i.product_id === selectedProductId))) {
      setSelectedProductId(items[0].product_id);
    } else if (items.length === 0) {
      setSelectedProductId(null);
    }
  }, [items, selectedProductId]);

  const detailQuery = useQuery({
    queryKey: ["intelligence-detail", selectedProductId, lookbackDays],
    queryFn: () => intelligenceApi.getProductDetail(selectedProductId!, lookbackDays),
    enabled: selectedProductId !== null,
  });

  // Transform chronological supplier points into Recharts multi-series rows by date
  const { chartRows, supplierSeries } = useMemo(() => {
    const trend = detailQuery.data?.trend ?? [];
    const suppliers = Array.from(new Set(trend.map((pt) => pt.supplier_name)));
    const byDate = new Map<string, Record<string, string | number>>();

    for (const pt of trend) {
      const existing = byDate.get(pt.purchase_date) ?? { date: pt.purchase_date };
      existing[pt.supplier_name] = Number((pt.unit_price_paise / 100).toFixed(2));
      byDate.set(pt.purchase_date, existing);
    }

    return {
      chartRows: Array.from(byDate.values()),
      supplierSeries: suppliers,
    };
  }, [detailQuery.data]);

  return (
    <div>
      <PageHeader
        title="Price Intelligence"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setPoModalOpen(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded-md bg-[#14532D] px-3 text-xs font-medium text-white hover:bg-[#166534]"
            >
              <FileText className="h-3.5 w-3.5" />
              Generate Supplier POs
            </button>
            <a
              href={`/api/v1/intelligence/reorder-sheet.csv?lookback_days=${lookbackDays}&min_gap_pct=${minGapPct}`}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5 text-[#14532D]" />
              Export Reorder Sheet (CSV)
            </a>
          </div>
        }
      />

      {/* Historical Rate Disclaimer Banner */}
      <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#14532D]" />
        <div>
          <span className="font-medium text-slate-800">Historical Purchase Basis:</span>{" "}
          {listQuery.data?.disclaimer ??
            "All comparisons reflect verified historical purchase invoices only — not guaranteed current supplier quotations."}
          {(listQuery.data?.total_excluded_records ?? 0) > 0 && (
            <span className="ml-2 font-medium text-amber-800">
              ({listQuery.data?.total_excluded_records} ambiguous/unconvertible purchase record(s)
              excluded from comparison.)
            </span>
          )}
        </div>
      </div>

      {/* Filter Strip */}
      <Card className="mb-5">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search SKU or product..."
              className="h-9 pl-8 text-xs"
            />
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <label className="flex items-center gap-1.5 text-slate-600">
              Lookback:
              <select
                aria-label="Lookback period"
                value={lookbackDays}
                onChange={(e) => setLookbackDays(Number(e.target.value))}
                className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-800"
              >
                <option value={30}>Last 30 days</option>
                <option value={90}>Last 90 days</option>
                <option value={180}>Last 180 days</option>
                <option value={365}>Last 365 days</option>
              </select>
            </label>

            <label className="flex items-center gap-1.5 text-slate-600">
              Min Gap:
              <select
                aria-label="Minimum price difference threshold"
                value={minGapPct}
                onChange={(e) => setMinGapPct(Number(e.target.value))}
                className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-800"
              >
                <option value={0}>All (0%+)</option>
                <option value={2}>≥ 2%</option>
                <option value={5}>≥ 5%</option>
                <option value={10}>≥ 10%</option>
              </select>
            </label>
          </div>
        </div>
      </Card>

      {/* Master Product Comparison Table */}
      <Card className="mb-5">
        <DataTableContainer>
          <thead>
            <DataTableHeaderRow>
              <th className="px-5 py-3">Product &amp; Canonical Unit</th>
              <th className="px-4 py-3 text-right">Suppliers</th>
              <th className="px-4 py-3 text-right">Latest Rate</th>
              <th className="px-4 py-3 text-right">Best Historical</th>
              <th className="px-4 py-3 text-right">Historical Avg</th>
              <th className="px-4 py-3 text-right">Highest Historical</th>
              <th className="px-5 py-3 text-right">Spread (₹ / %)</th>
            </DataTableHeaderRow>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((item) => {
              const selected = item.product_id === selectedProductId;
              return (
                <tr
                  key={item.product_id}
                  onClick={() => setSelectedProductId(item.product_id)}
                  className={cn(
                    "cursor-pointer transition-colors",
                    selected ? "bg-[#F0FDF4]/60" : "hover:bg-slate-50/70",
                  )}
                >
                  <td className="px-5 py-3.5">
                    <div className="font-medium text-slate-900">
                      {item.product_name}{" "}
                      <span className="text-xs font-normal text-slate-500">
                        ({item.pack_size_label})
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-slate-500">
                      {item.sku_code} · basis: {item.canonical_unit_key}
                      {item.excluded_count > 0 && ` · ${item.excluded_count} excluded`}
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-700">
                    {item.supplier_count}
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="font-mono text-xs font-medium text-slate-900">
                      {formatInrFromPaise(item.latest_rate_paise)}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {item.latest_supplier_name} · {formatShortDate(item.latest_purchase_date)}
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="font-mono text-xs font-semibold text-[#14532D]">
                      {formatInrFromPaise(item.best_historical_rate_paise)}
                    </div>
                    <div className="text-[11px] text-slate-500">{item.best_supplier_name}</div>
                    {item.best_standard_base_rate_paise !== null && item.standard_base_unit_label && (
                      <div className="font-mono text-[10px] text-slate-500">
                        {formatInrFromPaise(item.best_standard_base_rate_paise)}/
                        {item.standard_base_unit_label}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-700">
                    {formatInrFromPaise(item.average_historical_rate_paise)}
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="font-mono text-xs text-slate-800">
                      {formatInrFromPaise(item.highest_historical_rate_paise)}
                    </div>
                    <div className="text-[11px] text-slate-500">{item.highest_supplier_name}</div>
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    {item.supplier_count < 2 ? (
                      <StatusBadge tone="neutral">1 supplier only</StatusBadge>
                    ) : (
                      <div className="inline-flex flex-col items-end gap-0.5">
                        <span className="font-mono text-xs font-semibold text-slate-900">
                          {formatInrFromPaise(item.price_diff_paise)}
                        </span>
                        <StatusBadge tone={item.is_meaningful_gap ? "warning" : "neutral"}>
                          {item.pct_diff}%
                        </StatusBadge>
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
            {!listQuery.isLoading && items.length === 0 && (
              <tr>
                <td colSpan={7}>
                  <EmptyState
                    icon={LineChartIcon}
                    title="No comparable historical purchases yet"
                    description="Verify and approve invoices for products purchased across distributors to compare rates."
                  />
                </td>
              </tr>
            )}
          </tbody>
        </DataTableContainer>
      </Card>

      {/* Selected Product Detail: Supplier Breakdown & Historical Trend Chart */}
      {detailQuery.data && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <Card className="lg:col-span-6">
            <CardHeader>
              <div>
                <CardTitle>
                  Supplier Breakdown — {detailQuery.data.summary.product_name}
                </CardTitle>
                <CardDescription>
                  Unit basis: {detailQuery.data.summary.canonical_unit_key}
                </CardDescription>
              </div>
            </CardHeader>
            <DataTableContainer>
              <thead>
                <DataTableHeaderRow>
                  <th className="px-5 py-2.5">Supplier</th>
                  <th className="px-3 py-2.5 text-right">Latest Rate</th>
                  <th className="px-3 py-2.5 text-right">Best Hist.</th>
                  <th className="px-3 py-2.5 text-right">Avg Hist.</th>
                  <th className="px-5 py-2.5 text-right">Last Date</th>
                </DataTableHeaderRow>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {detailQuery.data.suppliers.map((sup) => (
                  <tr key={sup.supplier_id}>
                    <td className="px-5 py-3">
                      <div className="font-medium text-slate-900">{sup.supplier_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {sup.purchase_count} purchase(s) · {sup.total_normalized_quantity} units
                      </div>
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-xs text-slate-800">
                      {formatInrFromPaise(sup.latest_rate_paise)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-xs font-semibold text-[#14532D]">
                      {formatInrFromPaise(sup.best_rate_paise)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-xs text-slate-700">
                      {formatInrFromPaise(sup.average_rate_paise)}
                    </td>
                    <td className="px-5 py-3 text-right text-xs text-slate-500">
                      {formatShortDate(sup.last_purchase_date)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTableContainer>

            {detailQuery.data.excluded_purchases.length > 0 && (
              <div className="border-t border-amber-200 bg-amber-50/50 px-5 py-3 text-xs text-amber-900">
                <div className="mb-1 flex items-center gap-1.5 font-semibold">
                  <AlertCircle className="h-3.5 w-3.5" />
                  Excluded from Comparison ({detailQuery.data.excluded_purchases.length})
                </div>
                {detailQuery.data.excluded_purchases.map((ex) => (
                  <p key={ex.purchase_id} className="text-[11px] text-amber-800">
                    {ex.invoice_uid} ({ex.supplier_name}, {ex.raw_quantity} {ex.raw_unit}): {ex.reason}
                  </p>
                ))}
              </div>
            )}
          </Card>

          <Card className="lg:col-span-6">
            <CardHeader>
              <div>
                <CardTitle>Historical Unit Price Trend</CardTitle>
                <CardDescription>
                  Verified invoice rates (INR per {detailQuery.data.summary.canonical_unit_key})
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <div className="h-[240px] w-full min-w-0">
                <ResponsiveContainer width="100%" height={240} minWidth={0}>
                  <LineChart data={chartRows} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                    <CartesianGrid stroke="#F1F5F9" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="date"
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
                    />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    {supplierSeries.map((supName, idx) => (
                      <Line
                        key={supName}
                        type="monotone"
                        dataKey={supName}
                        stroke={SUPPLIER_COLORS[idx % SUPPLIER_COLORS.length]}
                        strokeWidth={2}
                        connectNulls
                        dot={{ r: 3 }}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {poModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-slate-200 bg-white p-5 shadow-xl">
            <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Supplier Purchase Orders</h2>
                <p className="text-xs text-slate-500">
                  Grouped by best historical supplier over the last {lookbackDays} days. Adjust quantities before sharing.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPoModalOpen(false)}
                className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Close PO modal"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {poQuery.isLoading ? (
              <div className="py-10 text-center text-xs text-slate-500">Generating supplier purchase orders...</div>
            ) : !poQuery.data?.orders.length ? (
              <div className="py-10 text-center text-xs text-slate-500">
                No reorder items found for the current filters.
              </div>
            ) : (
              <div className="space-y-4">
                {poQuery.data.orders.map((order) => {
                  const orderTotal = order.items.reduce((sum, item) => {
                    const key = `${order.supplier_name}:${item.product_id}`;
                    const qty = poQtyOverrides[key] ?? item.suggested_qty;
                    return sum + qty * item.unit_rate_paise;
                  }, 0);
                  const formattedText = [
                    `*Purchase Order — ${order.supplier_name}*`,
                    ...order.items.map((item, idx) => {
                      const key = `${order.supplier_name}:${item.product_id}`;
                      const qty = poQtyOverrides[key] ?? item.suggested_qty;
                      return `${idx + 1}. ${item.product_name} (${item.pack_size_label}) x ${qty} — ₹${((qty * item.unit_rate_paise) / 100).toFixed(2)}`;
                    }),
                    "",
                    `Estimated Total: ₹${(orderTotal / 100).toFixed(2)}`,
                  ].join("\n");

                  return (
                    <div key={order.supplier_name} className="rounded-lg border border-slate-200 p-4">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-semibold text-slate-900">{order.supplier_name}</h3>
                          <p className="text-[11px] text-slate-500">
                            {order.supplier_phone ? `Phone: ${order.supplier_phone} · ` : ""}
                            {order.credit_days > 0 ? `Credit: ${order.credit_days}d · ` : ""}
                            Est. Total: <span className="font-mono font-semibold text-slate-800">{formatInrFromPaise(orderTotal)}</span>
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              navigator.clipboard?.writeText(formattedText);
                              setCopiedSupplier(order.supplier_name);
                              setTimeout(() => setCopiedSupplier(null), 2000);
                            }}
                            className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            {copiedSupplier === order.supplier_name ? (
                              <>
                                <ClipboardCheck className="h-3.5 w-3.5 text-emerald-600" />
                                Copied
                              </>
                            ) : (
                              <>
                                <Copy className="h-3.5 w-3.5" />
                                Copy WhatsApp PO
                              </>
                            )}
                          </button>
                          <a
                            href={`https://wa.me/?text=${encodeURIComponent(formattedText)}`}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex h-8 items-center gap-1 rounded-md bg-[#14532D] px-2.5 text-xs font-medium text-white hover:bg-[#166534]"
                          >
                            Share on WhatsApp
                          </a>
                          <a
                            href={`data:text/plain;charset=utf-8,${encodeURIComponent(formattedText)}`}
                            download={`PO_${order.supplier_name.replace(/[^a-z0-9]+/gi, "_")}.txt`}
                            className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Download className="h-3.5 w-3.5 text-[#14532D]" />
                            .TXT
                          </a>
                        </div>
                      </div>
                      <div className="divide-y divide-slate-100 text-xs">
                        {order.items.map((item) => {
                          const key = `${order.supplier_name}:${item.product_id}`;
                          const qty = poQtyOverrides[key] ?? item.suggested_qty;
                          return (
                            <div key={item.product_id} className="flex items-center justify-between gap-3 py-2">
                              <div>
                                <div className="font-medium text-slate-800">{item.product_name}</div>
                                <div className="font-mono text-[11px] text-slate-400">
                                  {item.sku_code} · {item.pack_size_label} · {formatInrFromPaise(item.unit_rate_paise)}/pack
                                </div>
                              </div>
                              <div className="flex items-center gap-2">
                                <label className="text-[11px] text-slate-500">Qty</label>
                                <Input
                                  type="number"
                                  min={1}
                                  value={qty}
                                  onChange={(e) => {
                                    const next = Math.max(1, Number(e.target.value) || 1);
                                    setPoQtyOverrides((prev) => ({ ...prev, [key]: next }));
                                  }}
                                  className="h-7 w-16 text-right font-mono text-xs"
                                />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
