import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Clock,
  Info,
  RefreshCw,
  Send,
  Settings as SettingsIcon,
} from "lucide-react";
import { notificationsApi } from "@/lib/api";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import type { AlertStatus, NotificationStatus } from "@/types/notifications";
import { StatusBadge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  DataTableContainer,
  DataTableHeaderRow,
  EmptyState,
} from "@/components/ui/data-table";
import { KpiStrip, type KpiMetricItem } from "@/components/ui/kpi-strip";
import { PageHeader } from "@/components/ui/page-header";

const ALERT_TONE: Record<AlertStatus, BadgeTone> = {
  OPEN: "warning",
  ACKNOWLEDGED: "info",
  RESOLVED: "success",
};

const DELIVERY_TONE: Record<NotificationStatus, BadgeTone> = {
  PENDING: "warning",
  SENT: "success",
  MOCK_SENT: "success",
  FAILED: "danger",
};

const TRIGGER_LABEL: Record<string, string> = {
  SUPPLIER_GAP: "Supplier Rate Gap",
  HISTORICAL_SPIKE: "Historical Spike",
  THRESHOLD_CROSSED: "Threshold Crossed",
};

function formatTimestamp(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AlertsPage() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"alerts" | "history">("alerts");
  const [alertFilter, setAlertFilter] = useState<string>("ALL");
  const [logFilter, setLogFilter] = useState<string>("ALL");
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const alertsQuery = useQuery({
    queryKey: ["alerts", alertFilter],
    queryFn: () => notificationsApi.listAlerts({ status: alertFilter, limit: 100 }),
  });

  const logsQuery = useQuery({
    queryKey: ["notification-logs", logFilter],
    queryFn: () => notificationsApi.listLogs({ status: logFilter, limit: 100 }),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: number; status: AlertStatus }) =>
      notificationsApi.updateAlertStatus(id, status),
    onSuccess: (updated) => {
      setActionMsg(`Alert for ${updated.product_name} marked ${updated.status}.`);
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  const retryMut = useMutation({
    mutationFn: (logId: number) => notificationsApi.retryLog(logId),
    onSuccess: () => {
      setActionMsg("Notification queued for retry.");
      void queryClient.invalidateQueries({ queryKey: ["notification-logs"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  const alertCounts = alertsQuery.data?.status_counts ?? {};
  const logCounts = logsQuery.data?.status_counts ?? {};

  const kpis: KpiMetricItem[] = [
    {
      label: "Open Price Alerts",
      value: String(alertCounts.OPEN ?? 0),
      subtext: "Awaiting review or action",
    },
    {
      label: "Acknowledged Alerts",
      value: String(alertCounts.ACKNOWLEDGED ?? 0),
      subtext: "Reviewed by owner",
    },
    {
      label: "Notifications Delivered",
      value: String((logCounts.SENT ?? 0) + (logCounts.MOCK_SENT ?? 0)),
      subtext: `${logCounts.PENDING ?? 0} pending in queue`,
    },
    {
      label: "Failed Deliveries",
      value: String(logCounts.FAILED ?? 0),
      subtext: "Retryable from delivery history",
    },
  ];

  const alerts = alertsQuery.data?.items ?? [];
  const logs = logsQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alerts"
        subtitle="Verified historical rate alerts and Telegram delivery audit history."
        actions={
          <Link to="/settings">
            <Button variant="outline" size="sm">
              <SettingsIcon className="h-3.5 w-3.5" />
              Telegram Settings
            </Button>
          </Link>
        }
      />

      <KpiStrip items={kpis} />

      <div className="flex items-start gap-2.5 rounded-lg border border-emerald-200/80 bg-emerald-50/50 px-3.5 py-2.5 text-xs text-[#14532D]">
        <Info className="mt-0.5 h-4 w-4 shrink-0" />
        <p>
          {alertsQuery.data?.disclaimer ??
            "All comparisons reflect verified historical purchase invoices only — not guaranteed current supplier quotations. Confirm live rates before ordering."}
        </p>
      </div>

      {actionMsg && (
        <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-700">
          <span className="flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-[#14532D]" />
            {actionMsg}
          </span>
          <button
            type="button"
            className="text-slate-400 hover:text-slate-700"
            onClick={() => setActionMsg(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Sub-view tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTab("alerts")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === "alerts"
                ? "bg-[#14532D] text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            <Bell className="h-3.5 w-3.5" />
            Price Alerts ({alertCounts.ALL ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("history")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === "history"
                ? "bg-[#14532D] text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            <Send className="h-3.5 w-3.5" />
            Notification History ({logCounts.ALL ?? 0})
          </button>
        </div>

        {activeTab === "alerts" ? (
          <div className="flex items-center gap-1.5">
            {(["ALL", "OPEN", "ACKNOWLEDGED", "RESOLVED"] as const).map((st) => (
              <Button
                key={st}
                size="sm"
                variant={alertFilter === st ? "primary" : "outline"}
                onClick={() => setAlertFilter(st)}
              >
                {st}
              </Button>
            ))}
          </div>
        ) : (
          <div className="flex items-center gap-1.5">
            {(["ALL", "PENDING", "SENT", "FAILED"] as const).map((st) => (
              <Button
                key={st}
                size="sm"
                variant={logFilter === st ? "primary" : "outline"}
                onClick={() => setLogFilter(st)}
              >
                {st}
              </Button>
            ))}
          </div>
        )}
      </div>

      {activeTab === "alerts" ? (
        <Card>
          <CardContent className="p-0">
            {alertsQuery.isLoading ? (
              <div className="px-6 py-10 text-center text-sm text-slate-500">
                Loading price alerts...
              </div>
            ) : alerts.length === 0 ? (
              <EmptyState
                icon={AlertTriangle}
                title="No price alerts match this filter"
                description="Verified invoice approvals that cross your configured supplier gap or rate thresholds appear here automatically."
              />
            ) : (
              <DataTableContainer>
                <thead>
                  <DataTableHeaderRow>
                    <th className="px-4 py-3 font-medium">Product &amp; Pack</th>
                    <th className="px-4 py-3 font-medium">Trigger</th>
                    <th className="px-4 py-3 text-right font-medium">Higher / Recorded Rate</th>
                    <th className="px-4 py-3 text-right font-medium">Comparison / Historical Low</th>
                    <th className="px-4 py-3 text-right font-medium">Difference</th>
                    <th className="px-4 py-3 font-medium">Telegram Status</th>
                    <th className="px-4 py-3 font-medium">Status &amp; Actions</th>
                  </DataTableHeaderRow>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {alerts.map((row) => (
                    <tr key={row.id} className="hover:bg-slate-50/50">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{row.product_name}</p>
                        <p className="mt-0.5 text-xs text-slate-500">
                          <span className="font-mono">{row.sku_code}</span> · {row.pack_size_label}
                          {row.category ? ` · ${row.category}` : ""}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge tone="neutral">
                          {TRIGGER_LABEL[row.alert_type] ?? row.alert_type}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <p className="font-mono text-xs font-semibold text-slate-900">
                          {formatInrFromPaise(row.high_unit_price_paise)}/{row.canonical_unit_key}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {row.high_supplier_name} · {formatShortDate(row.high_purchase_date)}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <p className="font-mono text-xs font-semibold text-[#14532D]">
                          {formatInrFromPaise(row.low_unit_price_paise)}/{row.canonical_unit_key}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {row.low_supplier_name} · {formatShortDate(row.low_purchase_date)}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <p className="font-mono text-xs font-semibold text-amber-800">
                          +{formatInrFromPaise(row.price_diff_paise)}
                        </p>
                        <p className="font-mono text-[11px] text-slate-500">{row.pct_diff}%</p>
                      </td>
                      <td className="px-4 py-3">
                        {row.latest_notification ? (
                          <div>
                            <StatusBadge tone={DELIVERY_TONE[row.latest_notification.status]} withDot>
                              {row.latest_notification.status}
                            </StatusBadge>
                            <p className="mt-0.5 text-[11px] text-slate-400">
                              {row.latest_notification.attempt_count} attempt
                              {row.latest_notification.attempt_count === 1 ? "" : "s"}
                            </p>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-400">Not queued</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge tone={ALERT_TONE[row.status]} withDot>
                            {row.status}
                          </StatusBadge>
                          {row.status === "OPEN" && (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={statusMut.isPending}
                              onClick={() => statusMut.mutate({ id: row.id, status: "ACKNOWLEDGED" })}
                            >
                              Acknowledge
                            </Button>
                          )}
                          {row.status !== "RESOLVED" && (
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={statusMut.isPending}
                              onClick={() => statusMut.mutate({ id: row.id, status: "RESOLVED" })}
                            >
                              Resolve
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTableContainer>
            )}
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="p-0">
            {logsQuery.isLoading ? (
              <div className="px-6 py-10 text-center text-sm text-slate-500">
                Loading notification history...
              </div>
            ) : logs.length === 0 ? (
              <EmptyState
                icon={AlertTriangle}
                title="No notification logs recorded"
                description="Link Telegram and send a test alert in Settings or approve invoices to inspect delivery attempts and retries."
              />
            ) : (
              <DataTableContainer>
                <thead>
                  <DataTableHeaderRow>
                    <th className="px-4 py-3 font-medium">Event &amp; Channel</th>
                    <th className="px-4 py-3 font-medium">Summary</th>
                    <th className="px-4 py-3 font-medium">Recipient</th>
                    <th className="px-4 py-3 font-medium">Attempts</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 font-medium">Delivery / Error</th>
                    <th className="px-4 py-3 text-right font-medium">Action</th>
                  </DataTableHeaderRow>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/50">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{log.event_type}</p>
                        <p className="font-mono text-[11px] uppercase text-slate-500">
                          {log.channel}
                        </p>
                      </td>
                      <td className="max-w-xs px-4 py-3 text-slate-700">
                        <p className="truncate" title={log.payload_preview ?? ""}>
                          {log.payload_preview ?? "—"}
                        </p>
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-600">
                        {log.recipient_masked}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-700">
                        {log.attempt_count}/{log.max_attempts}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge tone={DELIVERY_TONE[log.status]} withDot>
                          {log.status}
                        </StatusBadge>
                      </td>
                      <td className="max-w-xs px-4 py-3 text-slate-600">
                        {log.status === "SENT" || log.status === "MOCK_SENT" ? (
                          <span>
                            Sent {formatTimestamp(log.sent_at)}
                            {log.external_message_id ? ` (${log.external_message_id})` : ""}
                          </span>
                        ) : log.error_message ? (
                          <span className="text-rose-700">{log.error_message}</span>
                        ) : log.next_retry_at ? (
                          <span className="inline-flex items-center gap-1 text-amber-800">
                            <Clock className="h-3 w-3" />
                            Scheduled {formatTimestamp(log.next_retry_at)}
                          </span>
                        ) : (
                          <span>Queued {formatTimestamp(log.created_at)}</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        {log.status !== "SENT" && log.status !== "MOCK_SENT" && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={retryMut.isPending}
                            onClick={() => retryMut.mutate(log.id)}
                          >
                            <RefreshCw className="h-3 w-3" />
                            Retry
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTableContainer>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
