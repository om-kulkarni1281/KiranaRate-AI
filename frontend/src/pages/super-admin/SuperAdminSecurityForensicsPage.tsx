import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import { superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { useToast } from "@/components/ui/toast";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { KpiStrip } from "@/components/ui/kpi-strip";
import { PageHeader } from "@/components/ui/page-header";
import { ConfirmActionModal } from "@/components/super-admin/ConfirmActionModal";
import type { PlatformAccount } from "@/types/superAdmin";

type ConfirmSpec = {
  title: string;
  description: string;
  confirmLabel: string;
  confirmTone: "danger" | "primary";
  onConfirm: () => void;
};

export function SuperAdminSecurityForensicsPage() {
  const qc = useQueryClient();
  const toast = useToast();

  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState("ALL");
  const [outcome, setOutcome] = useState("ALL");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);
  const [confirmSpec, setConfirmSpec] = useState<ConfirmSpec | null>(null);

  const forensicsQuery = useQuery({
    queryKey: ["super-admin", "security-forensics", search, severity, outcome, dateFrom, dateTo],
    queryFn: () =>
      superAdminApi.getSecurityForensics({
        search: search || undefined,
        severity,
        outcome,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        limit: 50,
      }),
  });

  const accountsQuery = useQuery({
    queryKey: ["super-admin", "accounts", "forensics-picker"],
    queryFn: () => superAdminApi.listAccounts({ limit: 50 }),
  });

  const historyQuery = useQuery({
    queryKey: ["super-admin", "account-security-history", selectedUserId],
    queryFn: () => superAdminApi.getAccountSecurityHistory(selectedUserId!),
    enabled: selectedUserId !== null,
  });

  const invalidateForensics = async () => {
    await qc.invalidateQueries({ queryKey: ["super-admin", "security-forensics"] });
    await qc.invalidateQueries({ queryKey: ["super-admin", "accounts"] });
    if (selectedUserId !== null) {
      await qc.invalidateQueries({ queryKey: ["super-admin", "account-security-history", selectedUserId] });
    }
  };

  const statusMut = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) =>
      superAdminApi.updateAccountStatus(id, active),
    onSuccess: async (res) => {
      await invalidateForensics();
      toast.success(`${res.username} is now ${res.is_active ? "active" : "suspended"}.`, {
        title: res.is_active ? "Account reactivated" : "Account suspended",
      });
      setConfirmSpec(null);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not update account status.", {
        title: "Account update failed",
      });
    },
  });

  const unlockMut = useMutation({
    mutationFn: (id: number) => superAdminApi.unlockAccount(id),
    onSuccess: async (res) => {
      await invalidateForensics();
      toast.success(res.message, { title: "Lockout check complete" });
      setConfirmSpec(null);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not unlock account.", {
        title: "Unlock failed",
      });
    },
  });

  const forceLogoutMut = useMutation({
    mutationFn: (id: number) => superAdminApi.forceLogoutAccount(id),
    onSuccess: async (res) => {
      await invalidateForensics();
      toast.success(res.message, { title: "Sessions revoked" });
      setConfirmSpec(null);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not revoke sessions.", {
        title: "Force logout failed",
      });
    },
  });

  const data = forensicsQuery.data;
  const counts = data?.summary_counts ?? {};

  const requestSuspendToggle = (acc: PlatformAccount) => {
    const nextActive = !acc.is_active;
    setConfirmSpec({
      title: nextActive ? `Reactivate ${acc.username}?` : `Suspend ${acc.username}?`,
      description: nextActive
        ? `Restores login access for ${acc.username}.`
        : `Suspends ${acc.username} and revokes all active sessions immediately.`,
      confirmLabel: nextActive ? "Reactivate" : "Suspend",
      confirmTone: nextActive ? "primary" : "danger",
      onConfirm: () => statusMut.mutate({ id: acc.id, active: nextActive }),
    });
  };

  const requestUnlock = (acc: PlatformAccount) => {
    setConfirmSpec({
      title: `Unlock ${acc.username}?`,
      description: `Clears any active temporary login lockout for ${acc.username} (${acc.email}).`,
      confirmLabel: "Unlock Account",
      confirmTone: "primary",
      onConfirm: () => unlockMut.mutate(acc.id),
    });
  };

  const requestForceLogout = (acc: PlatformAccount) => {
    setConfirmSpec({
      title: `Force logout ${acc.username}?`,
      description: `Increments session_version for ${acc.username}, invalidating all existing browser cookies.`,
      confirmLabel: "Revoke All Sessions",
      confirmTone: "danger",
      onConfirm: () => forceLogoutMut.mutate(acc.id),
    });
  };

  return (
    <div>
      <PageHeader
        title="Security Forensics Console"
        subtitle="Login telemetry, threat events, active lockouts, and audited account security controls."
      />

      {forensicsQuery.isLoading ? (
        <div className="h-32 animate-pulse rounded-lg border border-slate-200 bg-white" />
      ) : forensicsQuery.isError || !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load security forensics.
        </div>
      ) : (
        <div className="space-y-6">
          <KpiStrip
            items={[
              {
                label: "Successful Logins",
                value: String(counts.login_succeeded ?? 0),
                subtext: `${counts.login_failed ?? 0} failed attempts`,
              },
              {
                label: "Lockouts & Unauthorized",
                value: String((counts.account_lockouts ?? 0) + (counts.unauthorized_attempts ?? 0)),
                subtext: `${data.active_lockouts.length} currently locked`,
              },
              {
                label: "Session Revocations",
                value: String(counts.session_revocations ?? 0),
                subtext: "Password resets & force logouts",
              },
              {
                label: "Admin Actions",
                value: String(counts.admin_actions ?? 0),
                subtext: "Audited Super Admin mutations",
              },
            ]}
          />

          {data.active_lockouts.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <span className="font-semibold">Active Login Lockouts:</span>{" "}
                {data.active_lockouts.map((l) => `${l.identifier} (${l.retry_after_seconds}s)`).join(", ")}
              </div>
            </div>
          )}

          {/* Account Security Controls */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Account Security Controls</CardTitle>
              <CardDescription className="text-xs">
                Inspect login history, unlock temporary lockouts, suspend accounts, or revoke all sessions
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap items-center gap-3">
                <label htmlFor="forensics-account-select" className="text-xs font-medium text-slate-700">
                  Select Account:
                </label>
                <select
                  id="forensics-account-select"
                  value={selectedUserId ?? ""}
                  onChange={(e) => setSelectedUserId(e.target.value ? Number(e.target.value) : null)}
                  className="h-8 rounded-md border border-slate-200 bg-white px-2.5 text-xs text-slate-800"
                >
                  <option value="">Choose a user account...</option>
                  {(accountsQuery.data?.items ?? []).map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      {acc.username} ({acc.role}) — {acc.shop_name || "Platform"}
                    </option>
                  ))}
                </select>
              </div>

              {selectedUserId !== null && historyQuery.data && (
                <div className="rounded-md border border-slate-200 bg-slate-50/70 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                        <span>{historyQuery.data.account.username}</span>
                        <StatusBadge tone={historyQuery.data.account.is_active ? "success" : "danger"}>
                          {historyQuery.data.account.is_active ? "Active" : "Suspended"}
                        </StatusBadge>
                        {historyQuery.data.is_locked && (
                          <StatusBadge tone="danger">
                            Locked ({historyQuery.data.lockout_retry_after_seconds}s)
                          </StatusBadge>
                        )}
                      </div>
                      <div className="mt-0.5 text-xs text-slate-500">
                        {historyQuery.data.account.email} · {historyQuery.data.account.role} ·{" "}
                        {historyQuery.data.account.shop_name || "Platform"}
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => requestUnlock(historyQuery.data.account)}
                      >
                        Unlock Lockout
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => requestForceLogout(historyQuery.data.account)}
                      >
                        Force Logout All
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="primary"
                        className={
                          historyQuery.data.account.is_active
                            ? "bg-rose-600 text-white hover:bg-rose-700"
                            : undefined
                        }
                        onClick={() => requestSuspendToggle(historyQuery.data.account)}
                      >
                        {historyQuery.data.account.is_active ? "Suspend" : "Reactivate"}
                      </Button>
                    </div>
                  </div>

                  <div className="mt-3 border-t border-slate-200 pt-3">
                    <div className="mb-1.5 text-[11px] font-semibold uppercase text-slate-500">
                      Recent Account Security Events ({historyQuery.data.events.length})
                    </div>
                    {historyQuery.data.events.length === 0 ? (
                      <p className="text-xs text-slate-500">No security events recorded for this account.</p>
                    ) : (
                      <div className="max-h-44 space-y-1 overflow-y-auto text-xs">
                        {historyQuery.data.events.map((ev) => (
                          <div key={ev.id} className="flex items-center justify-between gap-2 py-0.5">
                            <span className="font-mono text-[11px] text-slate-800">{ev.event_type}</span>
                            <span className="text-[11px] text-slate-500">
                              {ev.ip_address || "—"} · {formatShortDate(ev.created_at)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Forensic Audit Log Explorer */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Audit Log Explorer</CardTitle>
              <CardDescription className="text-xs">
                Filter security events by severity, outcome, date range, or actor/metadata
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Input
                  placeholder="Search event, IP, metadata..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="h-8 w-56 text-xs"
                />
                <select
                  aria-label="Severity filter"
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                  className="h-8 rounded-md border border-slate-200 bg-white px-2 text-xs"
                >
                  <option value="ALL">All Severities</option>
                  <option value="INFO">INFO</option>
                  <option value="WARNING">WARNING</option>
                  <option value="CRITICAL">CRITICAL</option>
                </select>
                <select
                  aria-label="Outcome filter"
                  value={outcome}
                  onChange={(e) => setOutcome(e.target.value)}
                  className="h-8 rounded-md border border-slate-200 bg-white px-2 text-xs"
                >
                  <option value="ALL">All Outcomes</option>
                  <option value="SUCCESS">SUCCESS</option>
                  <option value="FAILURE">FAILURE</option>
                  <option value="BLOCKED">BLOCKED</option>
                </select>
                <Input
                  type="date"
                  aria-label="From date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                  className="h-8 w-36 text-xs"
                />
                <Input
                  type="date"
                  aria-label="To date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                  className="h-8 w-36 text-xs"
                />
              </div>

              {data.items.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-500">
                  No audit events match the selected filters.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Event</th>
                        <th className="py-2 pr-3">Severity</th>
                        <th className="py-2 pr-3">Outcome</th>
                        <th className="py-2 pr-3">Actor / Shop</th>
                        <th className="py-2 pr-3">IP</th>
                        <th className="py-2">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.items.map((item) => (
                        <tr key={item.id}>
                          <td className="py-2 pr-3 font-mono text-[11px] text-slate-900">{item.event_type}</td>
                          <td className="py-2 pr-3">
                            <StatusBadge
                              tone={
                                item.severity === "CRITICAL"
                                  ? "danger"
                                  : item.severity === "WARNING"
                                    ? "warning"
                                    : "neutral"
                              }
                            >
                              {item.severity}
                            </StatusBadge>
                          </td>
                          <td className="py-2 pr-3">
                            <StatusBadge
                              tone={
                                item.outcome === "BLOCKED"
                                  ? "danger"
                                  : item.outcome === "FAILURE"
                                    ? "warning"
                                    : "success"
                              }
                            >
                              {item.outcome}
                            </StatusBadge>
                          </td>
                          <td className="py-2 pr-3 text-slate-700">
                            {item.actor_username || "system"}{" "}
                            {item.shop_name ? <span className="text-slate-400">· {item.shop_name}</span> : null}
                          </td>
                          <td className="py-2 pr-3 font-mono text-[11px] text-slate-500">
                            {item.ip_address || "—"}
                          </td>
                          <td className="py-2 text-slate-500">{formatShortDate(item.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      <ConfirmActionModal
        open={confirmSpec !== null}
        title={confirmSpec?.title ?? ""}
        description={confirmSpec?.description ?? ""}
        confirmLabel={confirmSpec?.confirmLabel}
        confirmTone={confirmSpec?.confirmTone}
        pending={statusMut.isPending || unlockMut.isPending || forceLogoutMut.isPending}
        onCancel={() => setConfirmSpec(null)}
        onConfirm={() => confirmSpec?.onConfirm()}
      />
    </div>
  );
}
