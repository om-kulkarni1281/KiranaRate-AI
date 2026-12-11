import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CheckCircle2,
  Copy,
  Link2,
  LogOut,
  Plus,
  RefreshCw,
  Send,
  Server,
  ShieldCheck,
  Unlink,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { useI18n, type AppLanguage } from "@/lib/i18n";
import { ApiError, authApi, notificationsApi } from "@/lib/api";
import { formatShortDate, inputToPaise, paiseToInput } from "@/lib/format";
import type { NotificationFrequency, TelegramLinkTokenResponse } from "@/types/notifications";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { TelegramOnboardingCard } from "@/components/telegram/TelegramOnboardingCard";

export function SettingsPage() {
  const { user, logout, refreshStatus } = useAuth();
  const { lang, setLang } = useI18n();
  const queryClient = useQueryClient();

  const isOwnerOrAdmin = (user?.role ?? "ADMIN").toUpperCase() !== "STAFF";
  const isSuperAdmin = (user?.role ?? "").toUpperCase() === "SUPER_ADMIN";
  const [staffFullName, setStaffFullName] = useState("");
  const [staffUsername, setStaffUsername] = useState("");
  const [staffEmail, setStaffEmail] = useState("");
  const [staffPassword, setStaffPassword] = useState("");

  const staffQuery = useQuery({
    queryKey: ["staff-members"],
    queryFn: authApi.listStaff,
    enabled: isOwnerOrAdmin,
  });

  const createStaffMutation = useMutation({
    mutationFn: () =>
      authApi.createStaff({
        full_name: staffFullName,
        username: staffUsername,
        email: staffEmail,
        password: staffPassword,
        confirm_password: staffPassword,
      }),
    onSuccess: () => {
      setStaffFullName("");
      setStaffUsername("");
      setStaffEmail("");
      setStaffPassword("");
      void queryClient.invalidateQueries({ queryKey: ["staff-members"] });
      setFeedback({ tone: "ok", text: "Staff account created with draft-review & upload permissions." });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text: err instanceof ApiError ? err.message : "Failed to create staff account.",
      });
    },
  });

  const toggleStaffMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: number; isActive: boolean }) =>
      authApi.updateStaffStatus(id, isActive),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["staff-members"] });
    },
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: authApi.getHealth,
  });

  const metricsQuery = useQuery({
    queryKey: ["system-metrics"],
    queryFn: authApi.getSystemMetrics,
  });

  const prefQuery = useQuery({
    queryKey: ["notification-preferences"],
    queryFn: notificationsApi.getPreferences,
  });

  // Form state synced from server preferences
  const [telegramEnabled, setTelegramEnabled] = useState(true);
  const [minGapPct, setMinGapPct] = useState("2.00");
  const [minGapInr, setMinGapInr] = useState("1.00");
  const [frequency, setFrequency] = useState<NotificationFrequency>("IMMEDIATE");
  const [preferredCategories, setPreferredCategories] = useState<string[]>([]);
  const [customCategory, setCustomCategory] = useState("");
  const [quietHoursEnabled, setQuietHoursEnabled] = useState(false);
  const [quietStart, setQuietStart] = useState("22:00");
  const [quietEnd, setQuietEnd] = useState("07:00");
  const [maxAlertsPerDay, setMaxAlertsPerDay] = useState("10");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");

  const [issuedToken, setIssuedToken] = useState<TelegramLinkTokenResponse | null>(null);
  const [feedback, setFeedback] = useState<{ tone: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    const p = prefQuery.data;
    if (!p) return;
    setTelegramEnabled(p.telegram_enabled);
    setMinGapPct(String(p.min_price_diff_pct));
    setMinGapInr(paiseToInput(p.min_price_diff_paise) || "1.00");
    setFrequency(p.frequency);
    setPreferredCategories(p.preferred_categories);
    setQuietHoursEnabled(p.quiet_hours_enabled);
    setQuietStart(p.quiet_hours_start);
    setQuietEnd(p.quiet_hours_end);
    setMaxAlertsPerDay(String(p.max_alerts_per_day));
  }, [prefQuery.data]);

  const savePrefsMut = useMutation({
    mutationFn: () => {
      const paise = inputToPaise(minGapInr);
      return notificationsApi.updatePreferences({
        telegram_enabled: telegramEnabled,
        min_price_diff_pct: minGapPct.trim() || "2.00",
        min_price_diff_paise: paise ?? 100,
        frequency,
        preferred_categories: preferredCategories,
        quiet_hours_enabled: quietHoursEnabled,
        quiet_hours_start: quietStart,
        quiet_hours_end: quietEnd,
        max_alerts_per_day: Math.max(1, Math.min(100, Number(maxAlertsPerDay) || 10)),
      });
    },
    onSuccess: () => {
      setFeedback({ tone: "ok", text: "Notification preferences saved." });
      void queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text: err instanceof ApiError ? err.message : "Could not save notification preferences.",
      });
    },
  });

  const issueTokenMut = useMutation({
    mutationFn: notificationsApi.generateTelegramLinkToken,
    onSuccess: (tok) => {
      setIssuedToken(tok);
      setFeedback({
        tone: "ok",
        text: "Verification token generated. Send the /start command to your Telegram bot before expiry.",
      });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text: err instanceof ApiError ? err.message : "Could not generate linking token.",
      });
    },
  });

  const verifyUpdatesMut = useMutation({
    mutationFn: notificationsApi.verifyTelegramUpdates,
    onSuccess: (res) => {
      setFeedback({ tone: res.linked ? "ok" : "err", text: res.message });
      if (res.linked) {
        setIssuedToken(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text: err instanceof ApiError ? err.message : "Failed checking bot updates.",
      });
    },
  });

  const unlinkMut = useMutation({
    mutationFn: notificationsApi.unlinkTelegram,
    onSuccess: () => {
      setIssuedToken(null);
      setFeedback({ tone: "ok", text: "Telegram account disconnected." });
      void queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text: err instanceof ApiError ? err.message : "Failed to disconnect Telegram.",
      });
    },
  });

  const testMut = useMutation({
    mutationFn: notificationsApi.sendTest,
    onSuccess: (res) => {
      setFeedback({
        tone: res.delivered ? "ok" : "err",
        text: res.message,
      });
      void queryClient.invalidateQueries({ queryKey: ["notification-logs"] });
    },
    onError: (err) => {
      setFeedback({
        tone: "err",
        text: err instanceof ApiError ? err.message : "Test notification failed.",
      });
    },
  });

  const pref = prefQuery.data;
  const knownCategories = Array.from(
    new Set([...(pref?.available_categories ?? []), ...preferredCategories]),
  );

  function toggleCategory(cat: string) {
    setPreferredCategories((prev) =>
      prev.some((c) => c.toLowerCase() === cat.toLowerCase())
        ? prev.filter((c) => c.toLowerCase() !== cat.toLowerCase())
        : [...prev, cat],
    );
  }

  function addCustomCategory() {
    const clean = customCategory.trim();
    if (!clean) return;
    if (!preferredCategories.some((c) => c.toLowerCase() === clean.toLowerCase())) {
      setPreferredCategories((prev) => [...prev, clean]);
    }
    setCustomCategory("");
  }

  async function copyCommand(cmd: string) {
    try {
      await navigator.clipboard.writeText(cmd);
      setFeedback({ tone: "ok", text: "Copied Telegram command to clipboard." });
    } catch {
      setFeedback({ tone: "err", text: "Clipboard copy unavailable; copy the command manually." });
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" />

      {feedback && (
        <div
          className={`flex items-center justify-between rounded-lg border px-4 py-2.5 text-xs ${
            feedback.tone === "ok"
              ? "border-emerald-200 bg-emerald-50/70 text-[#14532D]"
              : "border-rose-200 bg-rose-50/70 text-rose-800"
          }`}
        >
          <span className="flex items-center gap-1.5 font-medium">
            <CheckCircle2 className="h-3.5 w-3.5" />
            {feedback.text}
          </span>
          <button type="button" onClick={() => setFeedback(null)} className="opacity-70 hover:opacity-100">
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>Store Account</CardTitle>
                <CardDescription>
                  {user?.store_name ? `Workspace: ${user.store_name}` : "Authenticated store owner profile"}
                </CardDescription>
              </div>
            </div>
            <StatusBadge tone="success" withDot>
              {user?.role ?? "ADMIN"}
            </StatusBadge>
          </CardHeader>
          <CardContent className="space-y-4">
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-slate-500">Username</dt>
                <dd className="mt-0.5 font-medium text-slate-900">{user?.username ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Email</dt>
                <dd className="mt-0.5 font-medium text-slate-900">{user?.email ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Account Created</dt>
                <dd className="mt-0.5 font-mono text-xs text-slate-700">
                  {formatShortDate(user?.created_at)}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Session Protection</dt>
                <dd className="mt-0.5 text-xs text-slate-700">HTTP-Only Cookie + CSRF</dd>
              </div>
              <div className="sm:col-span-2 pt-1">
                <dt className="text-xs text-slate-500 mb-1.5">Display Language</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {(
                    [
                      ["en", "English"],
                      ["hi", "हिंदी"],
                      ["mr", "मराठी"],
                    ] as Array<[AppLanguage, string]>
                  ).map(([code, label]) => (
                    <button
                      key={code}
                      type="button"
                      onClick={() => setLang(code)}
                      className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                        lang === code
                          ? "border-[#14532D]/40 bg-[#F0FDF4] text-[#14532D]"
                          : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </dd>
              </div>
            </dl>

            <div className="space-y-2 border-t border-slate-100 pt-4">
              <p className="text-xs font-medium text-slate-700">Change Password</p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <Input
                  type="password"
                  placeholder="Current password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
                <Input
                  type="password"
                  placeholder="New password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
                <Input
                  type="password"
                  placeholder="Confirm new password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                />
              </div>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={!currentPassword || !newPassword || !confirmNewPassword}
                  onClick={async () => {
                    try {
                      await authApi.changePassword({
                        current_password: currentPassword,
                        new_password: newPassword,
                        confirm_new_password: confirmNewPassword,
                      });
                      setCurrentPassword("");
                      setNewPassword("");
                      setConfirmNewPassword("");
                      setFeedback({
                        tone: "ok",
                        text: "Password updated and all other active sessions signed out.",
                      });
                    } catch (err) {
                      setFeedback({
                        tone: "err",
                        text: err instanceof ApiError ? err.message : "Failed to change password.",
                      });
                    }
                  }}
                >
                  Update Password
                </Button>
                <Button variant="outline" size="sm" onClick={() => void logout()}>
                  <LogOut className="h-4 w-4" />
                  Sign Out
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={async () => {
                    try {
                      await authApi.logoutAll();
                      await refreshStatus();
                    } catch (err) {
                      setFeedback({
                        tone: "err",
                        text: err instanceof ApiError ? err.message : "Failed to revoke all sessions.",
                      });
                    }
                  }}
                >
                  Sign Out All Devices
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>System &amp; Provider Health</CardTitle>
                <CardDescription>Live backend connectivity &amp; active adapters</CardDescription>
              </div>
            </div>
            {healthQuery.data && (
              <StatusBadge tone={healthQuery.data.status === "ok" ? "success" : "danger"} withDot>
                {healthQuery.data.status.toUpperCase()}
              </StatusBadge>
            )}
          </CardHeader>
          <CardContent>
            {healthQuery.isLoading && (
              <p className="text-sm text-slate-500">Checking backend status...</p>
            )}
            {healthQuery.isError && (
              <p className="text-sm text-rose-700">Unable to reach backend `/health` endpoint.</p>
            )}
            {healthQuery.data && (
              <dl className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-xs text-slate-500">Environment</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.environment}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">SQLite Database</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.database}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">AI Extraction Provider</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.ai_provider}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Notification Provider</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.notification_provider}
                  </dd>
                </div>
              </dl>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Phase 5: Telegram Bot Connection & Notification Preferences */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {isSuperAdmin ? (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Link2 className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>Telegram Bot Connection</CardTitle>
                <CardDescription>
                  Platform Admin accounts do not use store-level Telegram invoice linking
                </CardDescription>
              </div>
            </div>
            {pref && (
              <StatusBadge tone={pref.telegram_connected ? "success" : "neutral"} withDot>
                {pref.telegram_connected ? "CONNECTED" : "NOT LINKED"}
              </StatusBadge>
            )}
          </CardHeader>
          <CardContent className="space-y-4">
            {pref && (
              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500">Linked Chat</dt>
                  <dd className="mt-0.5 font-mono font-medium text-slate-900">
                    {pref.telegram_connected
                      ? `${pref.telegram_username ? `@${pref.telegram_username} ` : ""}(${pref.telegram_chat_masked})`
                      : "None"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Bot Handle</dt>
                  <dd className="mt-0.5 font-mono font-medium text-slate-900">
                    {pref.bot_username ? `@${pref.bot_username}` : "Configured via .env"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Bot Token Status</dt>
                  <dd className="mt-0.5 font-medium text-slate-700">
                    {pref.bot_token_configured ? "Configured (hidden)" : "Not set (mock mode)"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Webhook Secret</dt>
                  <dd className="mt-0.5 font-medium text-slate-700">
                    {pref.webhook_secret_configured ? "Configured (hidden)" : "Not set"}
                  </dd>
                </div>
              </dl>
            )}

            {issuedToken && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs">
                <p className="font-medium text-[#14532D]">
                  Send this single-use verification command to{" "}
                  {issuedToken.bot_username ? `@${issuedToken.bot_username}` : "your Telegram bot"}:
                </p>
                <div className="mt-2 flex items-center justify-between gap-2 rounded border border-emerald-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900">
                  <span className="truncate">{issuedToken.start_command}</span>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => void copyCommand(issuedToken.start_command)}
                  >
                    <Copy className="h-3.5 w-3.5" />
                    Copy
                  </Button>
                </div>
                <p className="mt-1.5 text-[11px] text-slate-500">
                  Expires at {new Date(issuedToken.expires_at).toLocaleTimeString("en-IN")}.
                </p>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              {isSuperAdmin ? (
                <p className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  Super Admin accounts do not require store-level Telegram invoice linking. Store Owners connect their own Telegram accounts in Shop Settings, while platform operational alerts are configured in Super Admin Settings.
                </p>
              ) : (
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={issueTokenMut.isPending}
                  onClick={() => issueTokenMut.mutate()}
                >
                  <Link2 className="h-3.5 w-3.5" />
                  {pref?.telegram_connected ? "Relink Telegram" : "Connect Telegram"}
                </Button>
              )}

              {!isSuperAdmin && issuedToken && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={verifyUpdatesMut.isPending}
                  onClick={() => verifyUpdatesMut.mutate()}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Verify Bot Updates
                </Button>
              )}

              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={testMut.isPending || !pref?.telegram_connected}
                onClick={() => testMut.mutate()}
              >
                <Send className="h-3.5 w-3.5" />
                Send Test Notification
              </Button>

              {pref?.telegram_connected && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={unlinkMut.isPending}
                  onClick={() => unlinkMut.mutate()}
                >
                  <Unlink className="h-3.5 w-3.5" />
                  Disconnect
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
        ) : (
          <TelegramOnboardingCard pref={pref} />
        )}

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Bell className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>Notification Preferences</CardTitle>
                <CardDescription>
                  Thresholds, digest schedule, category filters &amp; quiet hours (IST)
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <label className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs">
              <span className="font-medium text-slate-800">Enable Telegram Price Alerts</span>
              <input
                type="checkbox"
                checked={telegramEnabled}
                onChange={(e) => setTelegramEnabled(e.target.checked)}
                className="h-4 w-4 accent-[#14532D]"
              />
            </label>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Min Diff (%)
                </label>
                <Input
                  type="number"
                  step="0.5"
                  min="0.1"
                  max="100"
                  value={minGapPct}
                  onChange={(e) => setMinGapPct(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Min Diff (₹)
                </label>
                <Input
                  type="number"
                  step="0.5"
                  min="0"
                  value={minGapInr}
                  onChange={(e) => setMinGapInr(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Daily Alert Cap
                </label>
                <Input
                  type="number"
                  min="1"
                  max="100"
                  value={maxAlertsPerDay}
                  onChange={(e) => setMaxAlertsPerDay(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Notification Frequency
              </label>
              <select
                value={frequency}
                onChange={(e) => setFrequency(e.target.value as NotificationFrequency)}
                className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900 focus:border-[#14532D] focus:outline-none"
              >
                <option value="IMMEDIATE">Immediate (Send as soon as bill approved)</option>
                <option value="HOURLY_DIGEST">Hourly Digest (Bundle recent alerts hourly)</option>
                <option value="DAILY_DIGEST">Daily Digest (Once daily at 09:00 IST)</option>
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-600">
                Preferred Categories{" "}
                <span className="font-normal text-slate-400">(leave empty for all)</span>
              </label>
              <div className="flex flex-wrap gap-1.5">
                {knownCategories.map((cat) => {
                  const selected = preferredCategories.some(
                    (c) => c.toLowerCase() === cat.toLowerCase(),
                  );
                  return (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => toggleCategory(cat)}
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors ${
                        selected
                          ? "border-[#14532D] bg-[#14532D] text-white"
                          : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      {cat}
                    </button>
                  );
                })}
              </div>
              <div className="mt-2 flex gap-2">
                <Input
                  placeholder="Add category (e.g. Staples)"
                  value={customCategory}
                  onChange={(e) => setCustomCategory(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addCustomCategory();
                    }
                  }}
                />
                <Button type="button" variant="outline" size="sm" onClick={addCustomCategory}>
                  <Plus className="h-3.5 w-3.5" />
                  Add
                </Button>
              </div>
            </div>

            <div className="space-y-2 rounded-lg border border-slate-200 p-3">
              <label className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-800">
                  Enable Quiet Hours (Defer delivery during rest hours)
                </span>
                <input
                  type="checkbox"
                  checked={quietHoursEnabled}
                  onChange={(e) => setQuietHoursEnabled(e.target.checked)}
                  className="h-4 w-4 accent-[#14532D]"
                />
              </label>
              {quietHoursEnabled && (
                <div className="grid grid-cols-2 gap-3 pt-1">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-500">
                      Start (IST HH:MM)
                    </label>
                    <Input
                      type="time"
                      value={quietStart}
                      onChange={(e) => setQuietStart(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-500">
                      End (IST HH:MM)
                    </label>
                    <Input
                      type="time"
                      value={quietEnd}
                      onChange={(e) => setQuietEnd(e.target.value)}
                    />
                  </div>
                </div>
              )}
            </div>

            <div className="flex justify-end border-t border-slate-100 pt-3">
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={savePrefsMut.isPending}
                onClick={() => savePrefsMut.mutate()}
              >
                Save Preferences
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Server className="h-4 w-4 text-[#14532D]" />
              System Diagnostics &amp; Monitoring
            </CardTitle>
            <CardDescription>
              Live API latency, Gemini extraction health, worker queues, storage usage, and latest backup status.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            {user?.role === "ADMIN" && (
              <a
                href="/api/v1/system/backup/download"
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Download Backup (.zip)
              </a>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => metricsQuery.refetch()}
              disabled={metricsQuery.isFetching}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {metricsQuery.data?.api && metricsQuery.data?.ai && metricsQuery.data?.queues && metricsQuery.data?.database && metricsQuery.data?.storage ? (
            <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg border border-slate-200 p-3">
                <p className="font-medium text-slate-500">API Performance</p>
                <p className="mt-1 font-semibold text-slate-900">
                  {metricsQuery.data.api.avg_ms} ms avg · {metricsQuery.data.api.p95_ms} ms p95
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  {metricsQuery.data.api.total_requests} requests · {metricsQuery.data.api.error_5xx_count} 5xx
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 p-3">
                <p className="font-medium text-slate-500">Gemini Extraction</p>
                <p className="mt-1 font-semibold text-slate-900">
                  {metricsQuery.data.ai.calls_succeeded}/{metricsQuery.data.ai.calls_total} succeeded
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  {metricsQuery.data.ai.last_latency_ms !== null
                    ? `Last: ${metricsQuery.data.ai.last_latency_ms} ms`
                    : "No scans yet"}
                  {metricsQuery.data.ai.calls_failed > 0
                    ? ` · ${metricsQuery.data.ai.calls_failed} failed`
                    : ""}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 p-3">
                <p className="font-medium text-slate-500">Queues &amp; Sweep</p>
                <p className="mt-1 font-semibold text-slate-900">
                  {metricsQuery.data.queues.queued_invoices + metricsQuery.data.queues.scanning_invoices} active scans
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Notifications: {metricsQuery.data.queues.sent_notifications} sent ·{" "}
                  {metricsQuery.data.queues.pending_notifications} pending
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 p-3">
                <p className="font-medium text-slate-500">Database &amp; Backups</p>
                <p className="mt-1 font-semibold text-slate-900">
                  {Math.round(metricsQuery.data.database.db_size_bytes / 1024)} KB DB ·{" "}
                  {metricsQuery.data.storage.invoice_files_count} bills
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  {metricsQuery.data.storage.backup_files_count} backup files ·{" "}
                  {metricsQuery.data.storage.latest_backup_at
                    ? formatShortDate(metricsQuery.data.storage.latest_backup_at)
                    : "No backups"}
                </p>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Loading runtime diagnostics...</p>
          )}
        </CardContent>
      </Card>

      {isOwnerOrAdmin && (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-[#14532D]" />
              Staff Accounts &amp; Role Access (RBAC)
            </CardTitle>
            <CardDescription>
              Staff can upload bills and save review drafts; only Owner/Admin can approve, reject, or mark Khata paid.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
              <Input
                placeholder="Staff full name"
                value={staffFullName}
                onChange={(e) => setStaffFullName(e.target.value)}
              />
              <Input
                placeholder="Username"
                value={staffUsername}
                onChange={(e) => setStaffUsername(e.target.value)}
              />
              <Input
                type="email"
                placeholder="Email"
                value={staffEmail}
                onChange={(e) => setStaffEmail(e.target.value)}
              />
              <Input
                type="password"
                placeholder="Temp password (8+ chars)"
                value={staffPassword}
                onChange={(e) => setStaffPassword(e.target.value)}
              />
              <Button
                type="button"
                size="sm"
                className="bg-[#14532D] hover:bg-[#166534]"
                disabled={
                  !staffFullName.trim() ||
                  !staffUsername.trim() ||
                  !staffEmail.trim() ||
                  staffPassword.length < 8 ||
                  createStaffMutation.isPending
                }
                onClick={() => createStaffMutation.mutate()}
              >
                <Plus className="h-4 w-4" />
                Add Staff
              </Button>
            </div>

            {staffQuery.data && staffQuery.data.length > 0 ? (
              <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {staffQuery.data.map((member) => (
                  <div key={member.id} className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs">
                    <div>
                      <span className="font-semibold text-slate-900">{member.owner_name || member.username}</span>{" "}
                      <span className="font-mono text-slate-500">@{member.username}</span>
                      <span className="ml-2 text-slate-400">{member.email}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge tone={member.is_active ? "success" : "danger"}>
                        {member.is_active ? "ACTIVE · STAFF" : "DISABLED"}
                      </StatusBadge>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={toggleStaffMutation.isPending}
                        onClick={() =>
                          toggleStaffMutation.mutate({ id: member.id, isActive: !member.is_active })
                        }
                      >
                        {member.is_active ? "Disable" : "Enable"}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">No staff accounts added yet.</p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
