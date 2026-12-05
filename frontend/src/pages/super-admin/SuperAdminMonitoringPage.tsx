import { useQuery } from "@tanstack/react-query";
import { superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";

export function SuperAdminMonitoringPage() {
  const monQuery = useQuery({
    queryKey: ["super-admin", "monitoring"],
    queryFn: superAdminApi.getMonitoring,
  });

  const data = monQuery.data;

  return (
    <div>
      <PageHeader
        title="Platform Monitoring"
        subtitle="Service health, AI/Telegram integration status, and recent failed background jobs."
      />

      {monQuery.isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading monitoring telemetry...
        </div>
      ) : !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load platform monitoring.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">Backend &amp; Database</CardDescription>
                <CardTitle className="text-base font-semibold">
                  <StatusBadge tone={data.database_connected ? "success" : "danger"} withDot>
                    {data.backend_status.toUpperCase()}
                  </StatusBadge>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-[11px] text-slate-500">
                API: {data.api_requests_total} req · {data.api_errors_total} errors
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">Gemini Extraction</CardDescription>
                <CardTitle className="text-base font-semibold">
                  <StatusBadge tone={data.gemini_configured ? "success" : "warning"} withDot>
                    {data.ai_provider.toUpperCase()}
                  </StatusBadge>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-[11px] text-slate-500">
                Model: {data.gemini_model} · {data.ai_calls_total} calls ({data.ai_failures_total} failed)
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">Telegram Integration</CardDescription>
                <CardTitle className="text-base font-semibold">
                  <StatusBadge tone={data.telegram_configured ? "success" : "neutral"} withDot>
                    {data.notification_provider.toUpperCase()}
                  </StatusBadge>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-[11px] text-slate-500">
                Polling: {data.telegram_polling_enabled ? "Enabled" : "Disabled"}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">Background Sweep</CardDescription>
                <CardTitle className="text-base font-semibold">
                  <StatusBadge tone={data.last_sweep_error ? "warning" : "success"} withDot>
                    {data.sweep_enabled ? "Running" : "Paused"}
                  </StatusBadge>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-[11px] text-slate-500">
                {data.last_sweep_at ? `Last: ${formatShortDate(data.last_sweep_at)}` : "Pending first sweep"}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Recent Failed Invoice Scans</CardTitle>
                <CardDescription className="text-xs">
                  Sanitized OCR failures (no keys or image files exposed).
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data.recent_failed_scans.length === 0 ? (
                  <p className="text-xs text-slate-500">No failed scans recorded.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {data.recent_failed_scans.map((scan) => (
                      <div key={scan.id} className="py-2.5">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-medium text-slate-900">{scan.invoice_uid}</span>
                          <span className="text-[11px] text-slate-400">
                            {scan.shop_name ?? `Store #${scan.store_id ?? "?"}`} · retries: {scan.retry_count}
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-rose-700">
                          {scan.error_message || "Scan failed"}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Recent Failed Notifications</CardTitle>
                <CardDescription className="text-xs">
                  Delivery errors across notification channels.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data.recent_failed_notifications.length === 0 ? (
                  <p className="text-xs text-slate-500">No failed notifications recorded.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {data.recent_failed_notifications.map((n) => (
                      <div key={n.id} className="py-2.5">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-medium uppercase text-slate-900">
                            {n.channel}
                          </span>
                          <span className="text-[11px] text-slate-400">
                            {formatShortDate(n.created_at)}
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-rose-700">
                          {n.error_message || "Delivery failed"}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
