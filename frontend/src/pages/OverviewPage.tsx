import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  Building2,
  FileText,
  TrendingUp,
} from "lucide-react";
import { invoicesApi } from "@/lib/api";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { KpiStrip, type KpiMetricItem } from "@/components/ui/kpi-strip";
import { PageHeader } from "@/components/ui/page-header";
import { InvoiceStatusBadge } from "@/components/invoices/InvoiceStatusBadge";

export function OverviewPage() {
  const invoicesQuery = useQuery({
    queryKey: ["invoices", "overview"],
    queryFn: () => invoicesApi.list({ limit: 5 }),
  });

  const counts = invoicesQuery.data?.status_counts ?? {};
  const totalInvoices = counts.ALL ?? 0;
  const pendingReview = counts.PENDING_REVIEW ?? 0;
  const postedInvoices = (counts.POSTED ?? 0) + (counts.APPROVED ?? 0);
  const recentItems = invoicesQuery.data?.items ?? [];

  const kpis: KpiMetricItem[] = [
    {
      label: "Total Verified Purchases",
      value: formatInrFromPaise(0),
      subtext: `${postedInvoices} posted invoice(s) in ledger`,
      tag: "Phase 4 ledger",
      tagTone: "neutral",
    },
    {
      label: "Invoices Processed",
      value: String(totalInvoices),
      subtext: `${pendingReview} awaiting human verification`,
      tag: pendingReview > 0 ? `${pendingReview} pending` : "Queue clear",
      tagTone: pendingReview > 0 ? "warning" : "positive",
    },
    {
      label: "Active Suppliers",
      value: "0",
      subtext: "0 tracked store SKUs",
      tag: "Phase 4 analytics",
      tagTone: "neutral",
    },
    {
      label: "Discovered Savings",
      value: formatInrFromPaise(0),
      subtext: "0 open supplier rate-gap alerts",
      tag: "Phase 4 analytics",
      tagTone: "neutral",
    },
  ];

  return (
    <div>
      <PageHeader
        title="Overview"
        subtitle="Verified purchase performance, supplier rate gaps, and recent invoice intake."
        actions={
          <StatusBadge tone="success" withDot>
            Ledger Synchronized
          </StatusBadge>
        }
      />

      <KpiStrip items={kpis} />

      <section className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader>
            <div>
              <CardTitle>Verified Purchase Trends</CardTitle>
              <CardDescription>
                Daily spend across verified and posted supplier invoices (INR)
              </CardDescription>
            </div>
            <span className="font-mono text-xs text-slate-500">{postedInvoices} posted</span>
          </CardHeader>
          <CardContent>
            <EmptyState
              icon={TrendingUp}
              title="Purchase ledger analytics activate in Phase 4"
              description="Approved invoices are safely recorded in the ledger; spend trend charts connect in Phase 4."
              action={
                <Link
                  to="/invoices"
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
                >
                  Manage Invoices <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
          </CardContent>
        </Card>

        <Card className="flex flex-col lg:col-span-4">
          <CardHeader>
            <div>
              <CardTitle>Recent Price Alerts</CardTitle>
              <CardDescription>Same-pack historical gaps</CardDescription>
            </div>
            <StatusBadge tone="neutral">0 Open</StatusBadge>
          </CardHeader>
          <CardContent className="flex-1">
            <EmptyState
              icon={AlertTriangle}
              title="No price alerts detected"
              description="Cross-supplier price comparisons and alerts activate in Phases 4 and 5."
            />
          </CardContent>
          <div className="border-t border-slate-100 px-5 py-3 text-[11px] text-slate-500">
            Historical invoice rates only — confirm live distributor quotes before ordering.
          </div>
        </Card>
      </section>

      <section className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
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
                      description="Uploaded wholesale bills will appear here with verification status."
                    />
                  </td>
                </tr>
              ) : (
                recentItems.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-mono text-[12px] font-medium text-slate-800">
                      <Link to={`/invoices/${inv.id}`} className="hover:text-[#14532D] hover:underline">
                        {inv.invoice_number ?? inv.invoice_uid}
                      </Link>
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {inv.supplier_name ?? inv.extracted_supplier_name ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-[12px] text-slate-500">
                      {formatShortDate(inv.invoice_date)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums text-slate-900">
                      {inv.total_paise !== null ? formatInrFromPaise(inv.total_paise) : "—"}
                    </td>
                    <td className="px-5 py-3">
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
              <CardTitle>Supplier Rate Insights</CardTitle>
              <CardDescription>Lowest-price share across matching SKUs</CardDescription>
            </div>
            <Link
              to="/suppliers"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
            >
              Directory <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent>
            <EmptyState
              icon={Building2}
              title="No supplier comparisons yet"
              description="Supplier rate efficiency metrics activate in Phase 4."
            />
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
