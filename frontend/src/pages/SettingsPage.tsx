import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Copy,
  Link2,
  LogOut,
  Plus,
  RefreshCw,
  Send,
  Server,
  ShieldCheck,
  Unlink,
  User as UserIcon,
  Users,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { ApiError, authApi, notificationsApi } from "@/lib/api";
import { formatShortDate, inputToPaise, paiseToInput } from "@/lib/format";
import type { NotificationFrequency, TelegramLinkTokenResponse } from "@/types/notifications";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { useToast } from "@/components/ui/toast";
import { TelegramOnboardingCard } from "@/components/telegram/TelegramOnboardingCard";

type SettingsTab = "account" | "telegram" | "team" | "diagnostics";

export function SettingsPage() {
  const { user, logout, refreshStatus } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const roleUpper = (user?.role ?? "ADMIN").toUpperCase();
  const isOwnerOrAdmin = roleUpper !== "STAFF";
  const isSuperAdmin = roleUpper === "SUPER_ADMIN";
  const isSystemAdmin = roleUpper === "ADMIN" || roleUpper === "SUPER_ADMIN";

  const requestedTab = searchParams.get("tab") as SettingsTab | null;
  const [activeTab, setActiveTab] = useState<SettingsTab>(() => {
    if (requestedTab === "telegram") return "telegram";
    if (requestedTab === "team" && isOwnerOrAdmin) return "team";
    if (requestedTab === "diagnostics" && isSystemAdmin) return "diagnostics";
    return "account";
  });

  useEffect(() => {
    if (requestedTab === "telegram") setActiveTab("telegram");
    else if (requestedTab === "team" && isOwnerOrAdmin) setActiveTab("team");
    else if (requestedTab === "diagnostics" && isSystemAdmin) setActiveTab("diagnostics");
  }, [requestedTab, isOwnerOrAdmin, isSystemAdmin]);

  function selectTab(tab: SettingsTab) {
    setActiveTab(tab);
    setSearchParams(tab === "account" ? {} : { tab }, { replace: true });
  }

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
      toast.success("Staff account created with draft-review & upload permissions.");
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to create staff account.");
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
    enabled: isSystemAdmin,
  });

  const metricsQuery = useQuery({
    queryKey: ["system-metrics"],
    queryFn: authApi.getSystemMetrics,
    enabled: isSystemAdmin,
  });

  const prefQuery = useQuery({
    queryKey: ["notification-preferences"],
    queryFn: notificationsApi.getPreferences,
  });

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
  const [profileOwnerName, setProfileOwnerName] = useState(user?.owner_name ?? "");
  const [profileStoreName, setProfileStoreName] = useState(user?.store_name ?? "");
  const [profileEmail, setProfileEmail] = useState(user?.email ?? "");
  const [profilePassword, setProfilePassword] = useState("");

  useEffect(() => {
    setProfileOwnerName(user?.owner_name ?? "");
    setProfileStoreName(user?.store_name ?? "");
    setProfileEmail(user?.email ?? "");
  }, [user?.owner_name, user?.store_name, user?.email]);

  const [issuedToken, setIssuedToken] = useState<TelegramLinkTokenResponse | null>(null);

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

  const updateProfileMut = useMutation({
    mutationFn: () =>
      authApi.updateProfile({
        owner_name: profileOwnerName.trim() || undefined,
        store_name: isOwnerOrAdmin && user?.store_id ? profileStoreName.trim() || undefined : undefined,
        email: profileEmail.trim() || undefined,
        current_password: profilePassword || undefined,
      }),
    onSuccess: async () => {
      setProfilePassword("");
      await refreshStatus();
      toast.success("Profile details updated.");
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Could not update profile.");
    },
  });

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
      toast.success("Notification preferences saved.");
      void queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Could not save notification preferences.");
    },
  });

  const verifyUpdatesMut = useMutation({
    mutationFn: notificationsApi.verifyTelegramUpdates,
    onSuccess: (res) => {
      if (res.linked) {
        toast.success(res.message);
        setIssuedToken(null);
      } else {
        toast.info(res.message);
      }
      void queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed checking bot updates.");
    },
  });

  const unlinkMut = useMutation({
    mutationFn: notificationsApi.unlinkTelegram,
    onSuccess: () => {
      setIssuedToken(null);
      toast.success("Telegram account disconnected.");
      void queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to disconnect Telegram.");
    },
  });

  const testMut = useMutation({
    mutationFn: notificationsApi.sendTest,
    onSuccess: (res) => {
      if (res.delivered) {
        toast.success(res.message);
      } else {
        toast.error(res.message);
      }
      void queryClient.invalidateQueries({ queryKey: ["notification-logs"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Test notification failed.");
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
      toast.success("Copied Telegram command to clipboard.");
    } catch {
      toast.error("Clipboard copy unavailable; copy the command manually.");
    }
  }

  const tabs: Array<{ id: SettingsTab; label: string; icon: typeof UserIcon; visible: boolean }> = [
    { id: "account", label: "Account & Security", icon: UserIcon, visible: true },
    { id: "telegram", label: "Telegram & Alerts", icon: Bell, visible: true },
    { id: "team", label: "Team & RBAC", icon: Users, visible: isOwnerOrAdmin },
    { id: "diagnostics", label: "System Diagnostics", icon: Server, visible: isSystemAdmin },
  ];

  return (
    <div className="space-y-5">
      <PageHeader title="Settings" />

      {/* Category Tab Bar */}
      <div
        role="tablist"
        aria-label="Settings sections"
        className="flex flex-wrap gap-1.5 rounded-xl border border-slate-200 bg-white p-1.5"
      >
        {tabs
          .filter((t) => t.visible)
          .map((tab) => {
            const Icon = tab.icon;
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => selectTab(tab.id)}
                className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors ${
                  selected
                    ? "bg-[#14532D] text-white shadow-sm"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
              </button>
            );
          })}
      </div>

      {/* Tab 1: Account & Security */}
      {activeTab === "account" && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>Account &amp; Security</CardTitle>
                <CardDescription>
                  {user?.store_name ? `Workspace: ${user.store_name}` : "Authenticated account profile"}
                </CardDescription>
              </div>
            </div>
            <StatusBadge tone="success" withDot>
              {user?.role ?? "ADMIN"}
            </StatusBadge>
          </CardHeader>
          <CardContent className="space-y-5">
            <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-xs text-slate-500">Username</dt>
                <dd className="mt-0.5 font-mono font-medium text-slate-900">
                  {user?.username ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Email</dt>
                <dd className="mt-0.5 truncate font-medium text-slate-900">
                  {user?.email ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Account Created</dt>
                <dd className="mt-0.5 text-slate-700">
                  {formatShortDate(user?.created_at)}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Session Protection</dt>
                <dd className="mt-0.5 text-xs text-slate-700">HTTP-Only Cookie + CSRF</dd>
              </div>
            </dl>

            <div className="space-y-3 border-t border-slate-100 pt-4">
              <div>
                <p className="text-xs font-semibold text-slate-800">Edit Profile &amp; Recovery Email</p>
                <p className="text-[11px] text-slate-500">
                  Keep your recovery email accurate for Forgot Password OTP delivery.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <Input
                  aria-label="Profile Name"
                  placeholder="Your name"
                  value={profileOwnerName}
                  onChange={(e) => setProfileOwnerName(e.target.value)}
                />
                {isOwnerOrAdmin && user?.store_id && (
                  <Input
                    aria-label="Store Name"
                    placeholder="Store name"
                    value={profileStoreName}
                    onChange={(e) => setProfileStoreName(e.target.value)}
                  />
                )}
                <Input
                  aria-label="Recovery Email"
                  type="email"
                  placeholder="Email address"
                  value={profileEmail}
                  onChange={(e) => setProfileEmail(e.target.value)}
                />
              </div>
              {profileEmail.trim().toLowerCase() !== (user?.email ?? "").trim().toLowerCase() && (
                <div className="max-w-xs">
                  <Input
                    aria-label="Current Password for Email Change"
                    type="password"
                    placeholder="Current password (required for email change)"
                    value={profilePassword}
                    onChange={(e) => setProfilePassword(e.target.value)}
                  />
                </div>
              )}
              <div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={updateProfileMut.isPending}
                  onClick={() => updateProfileMut.mutate()}
                >
                  Save Profile
                </Button>
              </div>
            </div>

            <div className="space-y-3 border-t border-slate-100 pt-4">
              <div>
                <p className="text-xs font-semibold text-slate-800">Change Password</p>
                <p className="text-[11px] text-slate-500">
                  Updating your password signs out all other active sessions.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <Input
                  type="password"
                  placeholder="Current password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
                <Input
                  type="password"
                  placeholder="New password (8+ chars)"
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
              <div className="flex flex-wrap gap-2 pt-1">
                <Button
                  size="sm"
                  variant="primary"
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
                      toast.success("Password updated and all other active sessions signed out.");
                    } catch (err) {
                      toast.error(err instanceof ApiError ? err.message : "Failed to change password.");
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
                      toast.error(err instanceof ApiError ? err.message : "Failed to revoke all sessions.");
                    }
                  }}
                >
                  Sign Out All Devices
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Tab 2: Telegram Integration & Notification Preferences */}
      {activeTab === "telegram" && (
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
                  <p className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                    Super Admin accounts do not require store-level Telegram invoice linking. Store Owners connect their own Telegram accounts in Shop Settings, while platform operational alerts are configured in Super Admin Settings.
                  </p>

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
                    Control when and which price-gap alerts reach your Telegram
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {/* Group 1: Alert Delivery */}
              <div className="space-y-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Alert Delivery
                </p>
                <label className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-800">Enable Telegram Price Alerts</span>
                  <input
                    type="checkbox"
                    checked={telegramEnabled}
                    onChange={(e) => setTelegramEnabled(e.target.checked)}
                    className="h-4 w-4 accent-[#14532D]"
                  />
                </label>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
              </div>

              {/* Group 2: Price Gap Thresholds */}
              <div className="space-y-2.5 border-t border-slate-100 pt-3">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Price Gap Thresholds
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Only alert when a bill rate exceeds your lowest historical supplier price by both thresholds.
                  </p>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
                </div>
              </div>

              {/* Group 3: Categories */}
              <div className="space-y-2 border-t border-slate-100 pt-3">
                <label className="block text-xs font-medium text-slate-600">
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
                <div className="flex gap-2">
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

              {/* Group 4: Quiet Hours */}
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
      )}

      {/* Tab 3: Team Management & RBAC (Owner / Admin only) */}
      {activeTab === "team" && isOwnerOrAdmin && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-[#14532D]" />
              Staff Accounts &amp; Role Access (RBAC)
            </CardTitle>
            <CardDescription>
              Staff can upload bills and save review drafts; only Store Owner/Admin can approve, reject, or mark Khata paid.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-2 rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs sm:grid-cols-2">
              <div>
                <p className="font-semibold text-slate-800">Staff Can</p>
                <p className="mt-0.5 text-slate-600">
                  Upload purchase bills, match SKUs, and save review drafts.
                </p>
              </div>
              <div>
                <p className="font-semibold text-slate-800">Only Owner / Admin Can</p>
                <p className="mt-0.5 text-slate-600">
                  Approve/reject invoices, post to Purchase Ledger, record Khata payments, and manage staff.
                </p>
              </div>
            </div>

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
                  <div
                    key={member.id}
                    className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-slate-900">
                        {member.owner_name || member.username}
                      </span>{" "}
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

      {/* Tab 4: System Diagnostics & Monitoring (Admin / Super Admin only) */}
      {activeTab === "diagnostics" && isSystemAdmin && (
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Server className="h-4 w-4 text-[#14532D]" />
                <div>
                  <CardTitle>System &amp; Provider Health</CardTitle>
                  <CardDescription>Live backend connectivity &amp; active adapters</CardDescription>
                </div>
              </div>
              <StatusBadge tone={healthQuery.data?.status === "ok" ? "success" : "warning"} withDot>
                {healthQuery.data?.status === "ok" ? "HEALTHY" : "CHECKING"}
              </StatusBadge>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div>
                <p className="text-xs text-slate-500">Environment</p>
                <p className="mt-0.5 font-medium text-slate-900">
                  {healthQuery.data?.environment ?? "—"}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Database</p>
                <p className="mt-0.5 font-medium text-slate-900">
                  {healthQuery.data?.database ?? "—"}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">AI Extractor</p>
                <p className="mt-0.5 font-mono text-xs font-medium uppercase text-slate-900">
                  {healthQuery.data?.ai_provider ?? "—"}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Notification Adapter</p>
                <p className="mt-0.5 font-mono text-xs font-medium uppercase text-slate-900">
                  {healthQuery.data?.notification_provider ?? "—"}
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-3">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Server className="h-4 w-4 text-[#14532D]" />
                  Runtime Diagnostics &amp; Observability
                </CardTitle>
                <CardDescription>
                  API latency, Gemini extraction health, worker queues, storage usage, and latest backup status.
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
              {metricsQuery.data?.api &&
              metricsQuery.data?.ai &&
              metricsQuery.data?.queues &&
              metricsQuery.data?.database &&
              metricsQuery.data?.storage ? (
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
        </div>
      )}
    </div>
  );
}
