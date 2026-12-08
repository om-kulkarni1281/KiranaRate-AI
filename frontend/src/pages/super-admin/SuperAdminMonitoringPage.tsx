import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, HardDrive, RefreshCw, RotateCcw } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { useToast } from "@/components/ui/toast";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let val = bytes;
  let idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function SuperAdminMonitoringPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [historyRange, setHistoryRange] = useState<"24h" | "7d" | "30d">("24h");

  const obsQuery = useQuery({
    queryKey: ["super-admin", "observability"],
    queryFn: superAdminApi.getObservability,
    refetchInterval: 30_000,
  });

  const historyQuery = useQuery({
    queryKey: ["super-admin", "observability", "history", historyRange],
    queryFn: () => superAdminApi.getObservabilityHistory(historyRange),
  });

  const backupQuery = useQuery({
    queryKey: ["super-admin", "backups", "status"],
    queryFn: superAdminApi.getBackupStatus,
  });
  const telegramQuery = useQuery({
    queryKey: ["super-admin", "telegram"],
    queryFn: superAdminApi.getTelegramStatus,
  });
  const [tgFilter, setTgFilter] = useState<"ALL" | "LINKED" | "UNLINKED" | "DISABLED">("ALL");

  const toggleTgMut = useMutation({
    mutationFn: ({ storeId, enabled }: { storeId: number; enabled: boolean }) =>
      superAdminApi.toggleShopTelegram(storeId, enabled),
    onSuccess: async (res) => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "telegram"] });
      toast.success(
        `${res.shop_name} Telegram ${res.telegram_enabled ? "enabled" : "disabled"}.`,
        { title: "Telegram integration updated" },
      );
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not update Telegram status.");
    },
  });

  const disconnectTgMut = useMutation({
    mutationFn: (storeId: number) => superAdminApi.disconnectShopTelegram(storeId),
    onSuccess: async (res) => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "telegram"] });
      toast.success(`Disconnected Telegram for ${res.shop_name}.`, {
        title: "Telegram disconnected",
      });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not disconnect Telegram.");
    },
  });

  const testBotMut = useMutation({
    mutationFn: () => superAdminApi.testCentralTelegram(),
    onSuccess: (res) => {
      if (res.ok) {
        toast.success(res.detail, { title: "Central Bot Reachable" });
      } else {
        toast.error(res.detail, { title: "Central Bot Check Failed" });
      }
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not test Telegram bot.");
    },
  });

  const runBackupMut = useMutation({
    mutationFn: () => superAdminApi.runBackupNow(),
    onSuccess: async (res) => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "backups", "status"] });
      await qc.invalidateQueries({ queryKey: ["super-admin", "observability"] });
      toast.success(`Backup verified (${res.latest_backup_name ?? "ok"}).`, {
        title: "Manual backup complete",
      });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not run manual backup.", {
        title: "Backup failed",
      });
    },
  });

  const rescanOneMut = useMutation({
    mutationFn: (invoiceId: number) => superAdminApi.rescanFailedInvoice(invoiceId),
    onSuccess: async (res) => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "observability"] });
      toast.success(res.message, { title: "Rescan queued" });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not queue rescan.", {
        title: "Rescan failed",
      });
    },
  });

  const rescanAllMut = useMutation({
    mutationFn: () => superAdminApi.rescanAllFailedInvoices(),
    onSuccess: async (res) => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "observability"] });
      toast.success(res.message, { title: "Bulk rescan queued" });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not queue bulk rescan.", {
        title: "Bulk rescan failed",
      });
    },
  });

  const data = obsQuery.data;

  return (
    <div>
      <PageHeader
        title="Advanced Observability"
        subtitle="System health, API latency, Gemini AI error taxonomy, Telegram polling, and worker alerts."
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void obsQuery.refetch()}
            disabled={obsQuery.isFetching}
          >
            <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${obsQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        }
      />

      {obsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg border border-slate-200 bg-white" />
          ))}
        </div>
      ) : obsQuery.isError || !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load platform observability telemetry.
        </div>
      ) : (
        <div className="space-y-6">
          {data.alerts.length > 0 && (
            <div className="space-y-2" role="region" aria-label="Operational alerts">
              {data.alerts.map((alert) => (
                <div
                  key={alert.id}
                  className={`flex items-start gap-2.5 rounded-lg border p-3 text-xs ${
                    alert.severity === "CRITICAL"
                      ? "border-rose-200 bg-rose-50 text-rose-900"
                      : "border-amber-200 bg-amber-50 text-amber-900"
                  }`}
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <div className="font-semibold">
                      [{alert.component}] {alert.title}
                    </div>
                    <div className="mt-0.5 opacity-90">{alert.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* System Health Row */}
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
              <CardContent className="space-y-1 text-[11px] text-slate-500">
                <div>
                  DB: {formatBytes(data.database_size_bytes)} · WAL: {formatBytes(data.wal_size_bytes)}
                </div>
                <div>
                  Backups: {data.backup_files_count} files ({formatBytes(data.backup_total_bytes)})
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">API Latency &amp; Errors</CardDescription>
                <CardTitle className="text-base font-semibold">
                  {data.api_p50_ms ?? data.api_avg_ms} ms P50 · {data.api_p95_ms} ms P95
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-[11px] text-slate-500">
                <div>{data.api_requests_total} total requests</div>
                <div>
                  4xx: {data.api_4xx_total} · 5xx: {data.api_errors_total}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">Gemini AI Extraction</CardDescription>
                <CardTitle className="text-base font-semibold">
                  <StatusBadge tone={data.gemini_configured ? "success" : "warning"} withDot>
                    {data.ai_provider.toUpperCase()} · {data.gemini_model}
                  </StatusBadge>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-[11px] text-slate-500">
                <div>
                  {data.ai_calls_total} calls ({data.ai_calls_succeeded} ok / {data.ai_failures_total} fail)
                </div>
                <div>
                  Success:{" "}
                  {data.ai_success_rate_pct !== null ? `${data.ai_success_rate_pct}%` : "No calls yet"} ·
                  DB retries: {data.invoice_retry_total}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="text-xs">Telegram &amp; Worker</CardDescription>
                <CardTitle className="text-base font-semibold">
                  <StatusBadge tone={data.last_sweep_error ? "warning" : "success"} withDot>
                    {data.sweep_enabled ? "Worker Active" : "Worker Paused"}
                  </StatusBadge>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-[11px] text-slate-500">
                <div>
                  TG Polling: {data.telegram_polling_enabled ? "On" : "Off"} · Polls:{" "}
                  {data.telegram_polls_total} ({data.telegram_poll_failures} err) · WA:{" "}
                  {data.whatsapp_enabled ? (data.whatsapp_configured ? "Ready" : "Incomplete") : "Off"}
                </div>
                <div>
                  Sweeps: {data.worker_runs_total} ·{" "}
                  {data.worker_last_duration_ms !== null
                    ? `${data.worker_last_duration_ms} ms`
                    : "Pending"}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* P2: Persistent Telemetry Trends & Backup Intelligence */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-sm font-semibold">Persistent Telemetry Trends</CardTitle>
                  <CardDescription className="text-xs">
                    Minute-bucketed API latency (P50/P95) &amp; error history surviving restarts
                  </CardDescription>
                </div>
                <div className="flex gap-1">
                  {(["24h", "7d", "30d"] as const).map((r) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => setHistoryRange(r)}
                      className={`rounded border px-2 py-1 text-[11px] font-medium ${
                        historyRange === r
                          ? "border-[#14532D]/30 bg-[#F0FDF4] text-[#14532D]"
                          : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              </CardHeader>
              <CardContent className="h-56">
                {!historyQuery.data?.has_persisted_data ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No persisted rollups yet for {historyRange}. Rollups flush automatically every sweep cycle.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={historyQuery.data.points}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis
                        dataKey="bucket_ts"
                        tickFormatter={(v: string) => v.slice(11, 16)}
                        tick={{ fontSize: 10 }}
                        minTickGap={20}
                      />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey="api_p50_ms" name="P50 (ms)" stroke="#059669" dot={false} />
                      <Line type="monotone" dataKey="api_p95_ms" name="P95 (ms)" stroke="#0F172A" dot={false} />
                      <Line type="monotone" dataKey="ai_failed" name="AI Failed" stroke="#E11D48" dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-1.5 text-sm font-semibold">
                    <HardDrive className="h-4 w-4 text-slate-600" />
                    Backup Intelligence
                  </CardTitle>
                  <CardDescription className="text-xs">Integrity, offsite sync &amp; disk usage</CardDescription>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={runBackupMut.isPending}
                  onClick={() => runBackupMut.mutate()}
                >
                  {runBackupMut.isPending ? "Running..." : "Run Backup Now"}
                </Button>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {!backupQuery.data ? (
                  <p className="text-slate-500">Loading backup telemetry...</p>
                ) : (
                  <>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Local Integrity</span>
                      <StatusBadge
                        tone={
                          backupQuery.data.integrity_status === "VERIFIED"
                            ? "success"
                            : backupQuery.data.integrity_status === "FAILED"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {backupQuery.data.integrity_status}
                      </StatusBadge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Checksum (SHA-256)</span>
                      <StatusBadge
                        tone={
                          backupQuery.data.checksum_status === "VERIFIED"
                            ? "success"
                            : backupQuery.data.checksum_status === "MISMATCH" ||
                                backupQuery.data.checksum_status === "FAILED"
                              ? "danger"
                              : "neutral"
                        }
                      >
                        {backupQuery.data.checksum_status ?? "UNAVAILABLE"}
                      </StatusBadge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Encryption (AES-256-GCM)</span>
                      <StatusBadge
                        tone={
                          backupQuery.data.offsite_encrypted
                            ? "success"
                            : backupQuery.data.encryption_configured
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {backupQuery.data.offsite_encrypted
                          ? "ENCRYPTED"
                          : backupQuery.data.encryption_configured
                            ? "READY"
                            : "NOT_CONFIGURED"}
                      </StatusBadge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Offsite Sync</span>
                      <StatusBadge
                        tone={
                          backupQuery.data.offsite_status === "VERIFIED"
                            ? "success"
                            : backupQuery.data.offsite_status === "FAILED"
                              ? "danger"
                              : "neutral"
                        }
                      >
                        {backupQuery.data.offsite_status}
                      </StatusBadge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Backup Worker</span>
                      <StatusBadge
                        tone={
                          backupQuery.data.worker_status === "HEALTHY"
                            ? "success"
                            : backupQuery.data.worker_status === "FAILED"
                              ? "danger"
                              : backupQuery.data.worker_status === "STALE"
                                ? "warning"
                                : "neutral"
                        }
                      >
                        {backupQuery.data.worker_status ?? "UNAVAILABLE"}
                      </StatusBadge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Restore Verification</span>
                      <StatusBadge
                        tone={
                          backupQuery.data.last_restore_test_status === "PASSED"
                            ? "success"
                            : backupQuery.data.last_restore_test_status === "FAILED"
                              ? "danger"
                              : "neutral"
                        }
                      >
                        {backupQuery.data.last_restore_test_status ?? "NOT_RUN"}
                      </StatusBadge>
                    </div>
                    <div className="space-y-1 border-t border-slate-100 pt-2 text-[11px] text-slate-600">
                      <div>
                        Last Backup:{" "}
                        {backupQuery.data.latest_backup_at
                          ? formatShortDate(backupQuery.data.latest_backup_at)
                          : "None yet"}
                        {backupQuery.data.latest_backup_size_bytes
                          ? ` (${formatBytes(backupQuery.data.latest_backup_size_bytes)})`
                          : ""}
                      </div>
                      {backupQuery.data.worker_heartbeat_at && (
                        <div>
                          Worker Heartbeat: {formatShortDate(backupQuery.data.worker_heartbeat_at)}
                        </div>
                      )}
                      {backupQuery.data.last_restore_test_at && (
                        <div>
                          Last Restore Test: {formatShortDate(backupQuery.data.last_restore_test_at)}
                        </div>
                      )}
                      <div>
                        Invoice Storage: {backupQuery.data.invoice_storage_files} files (
                        {formatBytes(backupQuery.data.invoice_storage_bytes)})
                      </div>
                      <div>
                        Backups: {backupQuery.data.backup_files_count} files (
                        {formatBytes(backupQuery.data.backup_total_bytes)})
                      </div>
                      {backupQuery.data.last_failure_message && (
                        <div className="rounded bg-rose-50 px-2 py-1 text-rose-700">
                          Last failure ({backupQuery.data.last_failure_at ? formatShortDate(backupQuery.data.last_failure_at) : "recent"}):{" "}
                          {backupQuery.data.last_failure_message}
                        </div>
                      )}
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Central Telegram Bot Management */}
          {telegramQuery.data && (
            <Card>
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-sm font-semibold">
                    Central Telegram Bot &amp; Shop Integrations
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Bot:{" "}
                    {telegramQuery.data.bot_username
                      ? `@${telegramQuery.data.bot_username}`
                      : "Unconfigured"}{" "}
                    · Linked shops: {telegramQuery.data.total_linked_shops} · Disabled:{" "}
                    {telegramQuery.data.disabled_shops_count} · Polls:{" "}
                    {telegramQuery.data.polls_total} ({telegramQuery.data.poll_failures} err)
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={testBotMut.isPending}
                    onClick={() => testBotMut.mutate()}
                  >
                    {testBotMut.isPending ? "Testing..." : "Test Bot"}
                  </Button>
                  {(["ALL", "LINKED", "UNLINKED", "DISABLED"] as const).map((f) => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => setTgFilter(f)}
                      className={`rounded border px-2 py-1 text-[11px] font-medium ${
                        tgFilter === f
                          ? "border-[#14532D]/30 bg-[#F0FDF4] text-[#14532D]"
                          : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                        <th className="py-2 pr-3">Shop</th>
                        <th className="py-2 pr-3">Owner</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2 pr-3">Linked Handle</th>
                        <th className="py-2 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {telegramQuery.data.shops
                        .filter((s) => {
                          if (tgFilter === "LINKED") return s.telegram_connected;
                          if (tgFilter === "UNLINKED") return !s.telegram_connected;
                          if (tgFilter === "DISABLED") return !s.telegram_enabled;
                          return true;
                        })
                        .map((s) => (
                          <tr key={s.store_id}>
                            <td className="py-2 pr-3 font-medium text-slate-900">{s.shop_name}</td>
                            <td className="py-2 pr-3 text-slate-600">{s.owner_username ?? "—"}</td>
                            <td className="py-2 pr-3">
                              <StatusBadge
                                tone={
                                  !s.telegram_enabled
                                    ? "danger"
                                    : s.telegram_connected
                                      ? "success"
                                      : "neutral"
                                }
                              >
                                {!s.telegram_enabled
                                  ? "DISABLED"
                                  : s.telegram_connected
                                    ? "LINKED"
                                    : "NOT LINKED"}
                              </StatusBadge>
                            </td>
                            <td className="py-2 pr-3 font-mono text-[11px] text-slate-600">
                              {s.telegram_username ? `@${s.telegram_username}` : s.telegram_chat_masked ?? "—"}
                            </td>
                            <td className="py-2 text-right">
                              <div className="inline-flex items-center gap-1.5">
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  disabled={toggleTgMut.isPending}
                                  onClick={() =>
                                    toggleTgMut.mutate({
                                      storeId: s.store_id,
                                      enabled: !s.telegram_enabled,
                                    })
                                  }
                                >
                                  {s.telegram_enabled ? "Disable" : "Enable"}
                                </Button>
                                {s.telegram_connected && (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    disabled={disconnectTgMut.isPending}
                                    onClick={() => disconnectTgMut.mutate(s.store_id)}
                                  >
                                    Disconnect
                                  </Button>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Slowest API Endpoints</CardTitle>
                <CardDescription className="text-xs">
                  Top normalized routes by average response time
                </CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                {data.slow_endpoints.length === 0 ? (
                  <p className="text-xs text-slate-500">No endpoint latency samples collected yet.</p>
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Endpoint</th>
                        <th className="py-2 pr-3 text-right">Count</th>
                        <th className="py-2 pr-3 text-right">Avg (ms)</th>
                        <th className="py-2 pr-3 text-right">Max (ms)</th>
                        <th className="py-2 text-right">5xx</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.slow_endpoints.map((ep) => (
                        <tr key={ep.endpoint}>
                          <td className="py-2 pr-3 font-mono text-[11px] text-slate-800">{ep.endpoint}</td>
                          <td className="py-2 pr-3 text-right font-mono">{ep.count}</td>
                          <td className="py-2 pr-3 text-right font-mono">{ep.avg_ms}</td>
                          <td className="py-2 pr-3 text-right font-mono">{ep.max_ms}</td>
                          <td className="py-2 text-right font-mono text-rose-700">{ep.errors}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">AI Error Categories &amp; Telegram Delivery</CardTitle>
                <CardDescription className="text-xs">
                  Runtime classification and notification pipeline counts
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div>
                  <div className="mb-1.5 font-medium text-slate-700">Gemini Error Categories</div>
                  {Object.keys(data.ai_error_categories).length === 0 ? (
                    <p className="text-slate-500">No runtime AI errors recorded since startup.</p>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(data.ai_error_categories).map(([cat, cnt]) => (
                        <StatusBadge key={cat} tone="warning">
                          {cat}: {cnt}
                        </StatusBadge>
                      ))}
                    </div>
                  )}
                </div>

                <div className="border-t border-slate-100 pt-3">
                  <div className="mb-1.5 font-medium text-slate-700">Telegram &amp; Notification Pipeline</div>
                  <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-600">
                    <div>Telegram Invoices Ingested: {data.telegram_invoices_total}</div>
                    <div>Notifications Sent: {data.notifications_sent_total}</div>
                    <div>Notifications Pending: {data.notifications_pending_total}</div>
                    <div>Notifications Failed: {data.notifications_failed_total}</div>
                  </div>
                  {data.telegram_last_poll_error && (
                    <p className="mt-2 rounded bg-rose-50 p-2 text-[11px] text-rose-700">
                      Last poll error: {data.telegram_last_poll_error}
                    </p>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-sm font-semibold">Recent Failed Invoice Scans</CardTitle>
                  <CardDescription className="text-xs">
                    Invoices that exhausted retry attempts (status: SCAN_FAILED)
                  </CardDescription>
                </div>
                {data.recent_failed_scans.length > 0 && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={rescanAllMut.isPending}
                    onClick={() => rescanAllMut.mutate()}
                  >
                    <RotateCcw className="mr-1.5 h-3 w-3" />
                    Rescan All
                  </Button>
                )}
              </CardHeader>
              <CardContent>
                {data.recent_failed_scans.length === 0 ? (
                  <p className="text-xs text-slate-500">No failed scans recorded.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {data.recent_failed_scans.map((scan) => (
                      <div key={scan.id} className="flex items-start justify-between gap-3 py-2.5 text-xs">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between font-medium text-slate-900">
                            <span>
                              #{scan.id} · {scan.shop_name || `Store ${scan.store_id ?? "—"}`}
                            </span>
                            <span className="text-[11px] text-slate-400">
                              retries: {scan.retry_count} · {formatShortDate(scan.updated_at)}
                            </span>
                          </div>
                          <div className="mt-0.5 text-[11px] text-rose-700">
                            {scan.error_message || "Scan failed"}
                          </div>
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={rescanOneMut.isPending}
                          onClick={() => rescanOneMut.mutate(scan.id)}
                        >
                          Rescan
                        </Button>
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
                  Outbound alert deliveries with FAILED status
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data.recent_failed_notifications.length === 0 ? (
                  <p className="text-xs text-slate-500">No failed notifications recorded.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {data.recent_failed_notifications.map((n) => (
                      <div key={n.id} className="py-2.5 text-xs">
                        <div className="flex items-center justify-between font-medium text-slate-900">
                          <span>
                            {n.channel} · Store #{n.store_id ?? "—"}
                          </span>
                          <span className="text-[11px] text-slate-400">
                            retries: {n.retry_count} · {formatShortDate(n.created_at)}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-rose-700">
                          {n.error_message || "Delivery failed"}
                        </div>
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
