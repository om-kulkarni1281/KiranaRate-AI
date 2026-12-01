import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  Building2,
  FileText,
  TrendingUp,
} from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { KpiStrip, type KpiMetricItem } from "@/components/ui/kpi-strip";
import { PageHeader } from "@/components/ui/page-header";
import { formatInrFromPaise } from "@/lib/format";

const INITIAL_OVERVIEW_KPIS: KpiMetricItem[] = [
  {
    label: "Total Verified Purchases",
    value: formatInrFromPaise(0),
    subtext: "0 posted invoices in ledger",
    tag: "Verified only",
    tagTone: "neutral",
  },
  {
    label: "Invoices Processed",
    value: "0",
    subtext: "0 awaiting human verification",
    tag: "Queue empty",
    tagTone: "neutral",
  },
  {
    label: "Active Suppliers",
    value: "0",
    subtext: "0 tracked store SKUs",
    tag: "Directory empty",
    tagTone: "neutral",
  },
  {
    label: "Discovered Savings",
    value: formatInrFromPaise(0),
    subtext: "0 open supplier rate-gap alerts",
    tag: "0 alerts",
    tagTone: "neutral",
  },
];

export function OverviewPage() {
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

      {/* 4 Clean Segmented KPI Cells */}
      <KpiStrip items={INITIAL_OVERVIEW_KPIS} />

      {/* Main Analytics + Recent Price Alerts Row */}
      <section className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader>
            <div>
              <CardTitle>Verified Purchase Trends</CardTitle>
              <CardDescription>
                Daily spend across verified and posted supplier invoices (INR)
              </CardDescription>
            </div>
            <span className="font-mono text-xs text-slate-500">0 invoices</span>
          </CardHeader>
          <CardContent>
            <EmptyState
              icon={TrendingUp}
              title="No verified purchase history yet"
              description="Approved and posted invoices will plot daily spend trends here once invoice processing is enabled in Phase 3."
              action={
                <Link
                  to="/invoices"
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#14532D] hover:underline"
                >
                  Go to Invoices <ArrowUpRight className="h-3.5 w-3.5" />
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
              description="Cross-supplier price gaps appear here after verified purchases exist for multiple suppliers."
            />
          </CardContent>
          <div className="border-t border-slate-100 px-5 py-3 text-[11px] text-slate-500">
            Historical invoice rates only — confirm live distributor quotes before ordering.
          </div>
        </Card>
      </section>

      {/* Bottom Row: Recent Invoices & Supplier Comparison */}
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
            <tbody>
              <tr>
                <td colSpan={5}>
                  <EmptyState
                    icon={FileText}
                    title="No invoices uploaded"
                    description="Uploaded wholesale bills will appear here with verification status."
                  />
                </td>
              </tr>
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
              description="Supplier rate efficiency metrics populate automatically from verified purchase records."
            />
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
