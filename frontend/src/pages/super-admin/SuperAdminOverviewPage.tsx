import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Activity, FileText, Package, Store, Users } from "lucide-react";
import { superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";

export function SuperAdminOverviewPage() {
  const overviewQuery = useQuery({
    queryKey: ["super-admin", "overview"],
    queryFn: superAdminApi.getOverview,
  });

  const data = overviewQuery.data;

  return (
    <div>
      <PageHeader
        title="Platform Overview"
        subtitle="Multi-tenant health, registered shops, and platform-wide usage metrics."
      />

      {overviewQuery.isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading platform metrics...
        </div>
      ) : overviewQuery.isError || !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load platform overview.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Card>
              <CardHeader className="border-b-0 pb-1.5">
                <CardDescription className="flex items-center justify-between text-xs">
                  <span>Registered Shops</span>
                  <Store className="h-4 w-4 text-[#14532D]" />
                </CardDescription>
                <CardTitle className="text-2xl font-semibold">{data.total_shops}</CardTitle>
              </CardHeader>
              <CardContent className="pt-0 text-[11px] text-slate-500">
                {data.active_shops} active · {data.inactive_shops} inactive
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="border-b-0 pb-1.5">
                <CardDescription className="flex items-center justify-between text-xs">
                  <span>Shop Owners &amp; Staff</span>
                  <Users className="h-4 w-4 text-slate-500" />
                </CardDescription>
                <CardTitle className="text-2xl font-semibold">
                  {data.total_shop_owners + data.total_staff}
                </CardTitle>
              </CardHeader>
              <CardContent className="pt-0 text-[11px] text-slate-500">
                {data.total_shop_owners} owners · {data.total_staff} staff
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="border-b-0 pb-1.5">
                <CardDescription className="flex items-center justify-between text-xs">
                  <span>Invoices Processed</span>
                  <FileText className="h-4 w-4 text-slate-500" />
                </CardDescription>
                <CardTitle className="text-2xl font-semibold">{data.total_invoices}</CardTitle>
              </CardHeader>
              <CardContent className="pt-0 text-[11px] text-slate-500">
                {data.invoice_status_counts.POSTED ?? 0} posted ·{" "}
                {data.invoice_status_counts.PENDING_REVIEW ?? 0} pending
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="border-b-0 pb-1.5">
                <CardDescription className="flex items-center justify-between text-xs">
                  <span>Catalog &amp; Suppliers</span>
                  <Package className="h-4 w-4 text-slate-500" />
                </CardDescription>
                <CardTitle className="text-2xl font-semibold">{data.total_products}</CardTitle>
              </CardHeader>
              <CardContent className="pt-0 text-[11px] text-slate-500">
                {data.total_suppliers} suppliers across shops
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="border-b-0 pb-1.5">
                <CardDescription className="flex items-center justify-between text-xs">
                  <span>New Signups</span>
                  <Activity className="h-4 w-4 text-[#14532D]" />
                </CardDescription>
                <CardTitle className="text-2xl font-semibold">{data.new_registrations_7d}</CardTitle>
              </CardHeader>
              <CardContent className="pt-0 text-[11px] text-slate-500">
                Last 7 days ({data.new_registrations_30d} in 30d)
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="text-sm font-semibold">Recent Platform Activity</CardTitle>
                  <CardDescription className="text-xs">
                    Latest authentication, shop, and administrative audit events.
                  </CardDescription>
                </div>
                <Link
                  to="/super-admin/audit-logs"
                  className="text-xs font-medium text-[#14532D] hover:underline"
                >
                  View all
                </Link>
              </CardHeader>
              <CardContent>
                {data.recent_activity.length === 0 ? (
                  <p className="text-xs text-slate-500">No recent audit events.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {data.recent_activity.map((ev) => (
                      <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                        <div>
                          <span className="font-mono font-medium text-slate-900">{ev.event_type}</span>
                          {ev.actor_username && (
                            <span className="ml-2 text-slate-500">by @{ev.actor_username}</span>
                          )}
                          {ev.shop_name && (
                            <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-700">
                              {ev.shop_name}
                            </span>
                          )}
                        </div>
                        <span className="text-[11px] text-slate-400">
                          {formatShortDate(ev.created_at)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">System Health</CardTitle>
                <CardDescription className="text-xs">Core platform integrations</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-600">Database</span>
                  <StatusBadge tone={data.system_health.database_connected ? "success" : "danger"} withDot>
                    {data.system_health.database_connected ? "Connected" : "Degraded"}
                  </StatusBadge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-600">AI Provider</span>
                  <span className="font-mono font-medium uppercase text-slate-900">
                    {data.system_health.ai_provider}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-600">Notifications</span>
                  <span className="font-mono font-medium uppercase text-slate-900">
                    {data.system_health.notification_provider}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-600">Telegram Polling</span>
                  <StatusBadge tone={data.system_health.telegram_polling_enabled ? "success" : "neutral"}>
                    {data.system_health.telegram_polling_enabled ? "Active" : "Disabled"}
                  </StatusBadge>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
