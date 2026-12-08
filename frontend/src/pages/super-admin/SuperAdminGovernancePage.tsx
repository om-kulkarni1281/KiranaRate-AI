import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { superAdminApi } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { useToast } from "@/components/ui/toast";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { ConfirmActionModal } from "@/components/super-admin/ConfirmActionModal";
import type { PlatformFeatureFlags } from "@/types/superAdmin";

const DEFAULT_FLAGS: PlatformFeatureFlags = {
  telegram_intake_enabled: true,
  price_intelligence_enabled: true,
  gst_export_enabled: true,
  tally_export_enabled: true,
  ai_sku_suggestions_enabled: true,
};

export function SuperAdminGovernancePage() {
  const qc = useQueryClient();
  const toast = useToast();

  const configQuery = useQuery({
    queryKey: ["super-admin", "governance", "config"],
    queryFn: superAdminApi.getGovernanceConfig,
  });
  const subsQuery = useQuery({
    queryKey: ["super-admin", "subscriptions"],
    queryFn: superAdminApi.listSubscriptions,
  });
  const onboardingQuery = useQuery({
    queryKey: ["super-admin", "onboarding"],
    queryFn: superAdminApi.getOnboarding,
  });

  const subMut = useMutation({
    mutationFn: ({
      storeId,
      planCode,
      status,
    }: {
      storeId: number;
      planCode?: string;
      status?: string;
    }) => superAdminApi.updateSubscription(storeId, { plan_code: planCode, status }),
    onSuccess: async (res) => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "subscriptions"] });
      toast.success(`${res.shop_name} updated (${res.plan_name}, ${res.status}).`, {
        title: "Subscription updated",
      });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not update subscription.", {
        title: "Subscription update failed",
      });
    },
  });

  const [maintenanceMode, setMaintenanceMode] = useState(false);
  const [maintenanceMessage, setMaintenanceMessage] = useState("");
  const [maintenanceEta, setMaintenanceEta] = useState("");
  const [adminAlertsEnabled, setAdminAlertsEnabled] = useState(false);
  const [adminAlertChatId, setAdminAlertChatId] = useState("");
  const [allowSelfReg, setAllowSelfReg] = useState(true);
  const [payStoreId, setPayStoreId] = useState<number>(0);
  const [payPlanCode, setPayPlanCode] = useState("STARTER");
  const [payAmountRupees, setPayAmountRupees] = useState("499");
  const [payRef, setPayRef] = useState("");
  const [payValidUntil, setPayValidUntil] = useState("2027-01-07");
  const [payGstNo, setPayGstNo] = useState("");
  const [maxUploadMb, setMaxUploadMb] = useState(5);
  const [alertGapPct, setAlertGapPct] = useState(2.0);
  const [apiErrThresh, setApiErrThresh] = useState(5.0);
  const [geminiFailThresh, setGeminiFailThresh] = useState(3);
  const [tgStaleMins, setTgStaleMins] = useState(15);
  const [flags, setFlags] = useState<PlatformFeatureFlags>(DEFAULT_FLAGS);
  const [confirmOpen, setConfirmOpen] = useState(false);

  useEffect(() => {
    const d = configQuery.data;
    if (!d) return;
    setMaintenanceMode(d.maintenance_mode);
    setMaintenanceMessage(d.maintenance_message);
    setMaintenanceEta(d.maintenance_eta ?? "");
    setAdminAlertsEnabled(Boolean(d.admin_alerts_enabled));
    setAdminAlertChatId(d.admin_alert_telegram_chat_id ?? "");
    setAllowSelfReg(d.allow_self_registration);
    setMaxUploadMb(d.max_upload_size_mb);
    setAlertGapPct(d.default_alert_min_gap_pct);
    setApiErrThresh(d.observability_api_error_rate_pct);
    setGeminiFailThresh(d.observability_gemini_failure_threshold);
    setTgStaleMins(d.observability_telegram_stale_minutes);
    setFlags(d.feature_flags);
  }, [configQuery.data]);

  const testAlertMut = useMutation({
    mutationFn: () => superAdminApi.testAdminAlert(),
    onSuccess: (res) => {
      if (res.ok) {
        toast.success(res.detail, { title: "Admin Alert Sent" });
      } else {
        toast.error(res.detail, { title: "Admin Alert Not Sent" });
      }
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not send test admin alert.");
    },
  });

  const saveMut = useMutation({
    mutationFn: () =>
      superAdminApi.updateGovernanceConfig({
        maintenance_mode: maintenanceMode,
        maintenance_message: maintenanceMessage,
        maintenance_eta: maintenanceEta,
        admin_alerts_enabled: adminAlertsEnabled,
        admin_alert_telegram_chat_id: adminAlertChatId,
        allow_self_registration: allowSelfReg,
        max_upload_size_mb: maxUploadMb,
        default_alert_min_gap_pct: alertGapPct,
        observability_api_error_rate_pct: apiErrThresh,
        observability_gemini_failure_threshold: geminiFailThresh,
        observability_telegram_stale_minutes: tgStaleMins,
        feature_flags: flags,
      }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "governance", "config"] });
      setConfirmOpen(false);
      toast.success("Platform configuration updated and audited.", { title: "Governance settings saved" });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not update governance settings.", {
        title: "Save failed",
      });
    },
  });

  const paymentsQuery = useQuery({
    queryKey: ["super-admin", "subscriptions", "payments"],
    queryFn: superAdminApi.listSubscriptionPayments,
  });

  const recordPayMut = useMutation({
    mutationFn: () => {
      const storeId = payStoreId || subsQuery.data?.items?.[0]?.store_id || 0;
      const amountPaise = Math.max(0, Math.round(Number(payAmountRupees || "0") * 100));
      return superAdminApi.recordSubscriptionPayment(storeId, {
        plan_code: payPlanCode,
        amount_paise: amountPaise,
        payment_reference: payRef.trim(),
        gst_invoice_number: payGstNo.trim() || undefined,
        valid_until: payValidUntil,
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["super-admin", "subscriptions", "payments"] });
      setPayRef("");
      setPayGstNo("");
      toast.success("B2B renewal payment recorded and audited.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not record payment.");
    },
  });

  const data = configQuery.data;

  return (
    <div>
      <PageHeader
        title="Platform Governance & Settings"
        subtitle="Safe operational controls, feature flags, observability thresholds, and SaaS billing readiness."
        actions={
          <div className="flex gap-2">
            <Link to="/super-admin/shops">
              <Button type="button" variant="outline" size="sm">
                Manage Shops
              </Button>
            </Link>
            <Link to="/super-admin/accounts">
              <Button type="button" variant="outline" size="sm">
                Manage Accounts
              </Button>
            </Link>
          </div>
        }
      />

      {configQuery.isLoading ? (
        <div className="h-40 animate-pulse rounded-lg border border-slate-200 bg-white" />
      ) : configQuery.isError || !data ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Failed to load platform governance configuration.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Platform Access &amp; Maintenance</CardTitle>
                <CardDescription className="text-xs">
                  Maintenance mode pauses tenant API routes while keeping Super Admin and Auth accessible
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <label className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                  <div>
                    <div className="font-medium text-slate-900">Maintenance Mode</div>
                    <div className="text-[11px] text-slate-500">
                      Returns HTTP 503 to Shop Owner &amp; Staff API traffic during maintenance
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    aria-label="Maintenance Mode"
                    checked={maintenanceMode}
                    onChange={(e) => setMaintenanceMode(e.target.checked)}
                    className="h-4 w-4 accent-slate-900"
                  />
                </label>

                <div>
                  <label htmlFor="maint-msg" className="mb-1 block font-medium text-slate-700">
                    Maintenance Banner Message
                  </label>
                  <Input
                    id="maint-msg"
                    value={maintenanceMessage}
                    onChange={(e) => setMaintenanceMessage(e.target.value)}
                    className="text-xs"
                  />
                </div>

                <div>
                  <label htmlFor="maint-eta" className="mb-1 block font-medium text-slate-700">
                    Maintenance ETA (Optional)
                  </label>
                  <Input
                    id="maint-eta"
                    placeholder="e.g. Back by 11:30 PM IST"
                    value={maintenanceEta}
                    onChange={(e) => setMaintenanceEta(e.target.value)}
                    className="text-xs"
                  />
                </div>

                <label className="flex items-center justify-between rounded-md border border-slate-200 p-3">
                  <div>
                    <div className="font-medium text-slate-900">Allow Public Shop Registration</div>
                    <div className="text-[11px] text-slate-500">
                      Public signup always creates STORE_OWNER (never SUPER_ADMIN)
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    aria-label="Allow Public Shop Registration"
                    checked={allowSelfReg}
                    onChange={(e) => setAllowSelfReg(e.target.checked)}
                    className="h-4 w-4 accent-slate-900"
                  />
                </label>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-semibold">Operational &amp; Alert Thresholds</CardTitle>
                <CardDescription className="text-xs">
                  Controls observability warning thresholds and default limits (secrets are never exposed)
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2 text-xs">
                <div>
                  <label htmlFor="upload-mb" className="mb-1 block font-medium text-slate-700">
                    Max Upload Size (MB)
                  </label>
                  <Input
                    id="upload-mb"
                    type="number"
                    min={1}
                    max={20}
                    value={maxUploadMb}
                    onChange={(e) => setMaxUploadMb(Number(e.target.value))}
                    className="text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="alert-gap" className="mb-1 block font-medium text-slate-700">
                    Default Price Gap Alert (%)
                  </label>
                  <Input
                    id="alert-gap"
                    type="number"
                    step="0.5"
                    min={0.5}
                    max={50}
                    value={alertGapPct}
                    onChange={(e) => setAlertGapPct(Number(e.target.value))}
                    className="text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="err-rate" className="mb-1 block font-medium text-slate-700">
                    API 5xx Alert Threshold (%)
                  </label>
                  <Input
                    id="err-rate"
                    type="number"
                    step="0.5"
                    min={0.5}
                    max={50}
                    value={apiErrThresh}
                    onChange={(e) => setApiErrThresh(Number(e.target.value))}
                    className="text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="gem-fail" className="mb-1 block font-medium text-slate-700">
                    Gemini Failure Alert Count
                  </label>
                  <Input
                    id="gem-fail"
                    type="number"
                    min={1}
                    max={100}
                    value={geminiFailThresh}
                    onChange={(e) => setGeminiFailThresh(Number(e.target.value))}
                    className="text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="tg-stale" className="mb-1 block font-medium text-slate-700">
                    Telegram Stale Window (min)
                  </label>
                  <Input
                    id="tg-stale"
                    type="number"
                    min={2}
                    max={1440}
                    value={tgStaleMins}
                    onChange={(e) => setTgStaleMins(Number(e.target.value))}
                    className="text-xs"
                  />
                </div>
                <div className="sm:col-span-2 border-t border-slate-100 pt-3 space-y-3">
                  <label className="flex items-center justify-between rounded-md border border-slate-200 p-2.5">
                    <div>
                      <div className="font-medium text-slate-900">Platform Admin Telegram Alerts</div>
                      <div className="text-[11px] text-slate-500">
                        Push critical backup/sync failures to a dedicated Super Admin Telegram chat
                      </div>
                    </div>
                    <input
                      type="checkbox"
                      aria-label="Platform Admin Telegram Alerts"
                      checked={adminAlertsEnabled}
                      onChange={(e) => setAdminAlertsEnabled(e.target.checked)}
                      className="h-4 w-4 accent-slate-900"
                    />
                  </label>
                  <div className="flex flex-wrap items-end gap-2">
                    <div className="flex-1 min-w-[200px]">
                      <label htmlFor="admin-chat-id" className="mb-1 block font-medium text-slate-700">
                        Admin Telegram Chat ID
                      </label>
                      <Input
                        id="admin-chat-id"
                        placeholder="e.g. 123456789"
                        value={adminAlertChatId}
                        onChange={(e) => setAdminAlertChatId(e.target.value)}
                        className="text-xs"
                      />
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={testAlertMut.isPending}
                      onClick={() => testAlertMut.mutate()}
                    >
                      {testAlertMut.isPending ? "Sending..." : "Send Test Admin Alert"}
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Platform Feature Flags</CardTitle>
              <CardDescription className="text-xs">
                Supported capability toggles stored safely in platform_settings
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
              {(
                [
                  ["telegram_intake_enabled", "Telegram Bill Intake"],
                  ["price_intelligence_enabled", "Price Intelligence"],
                  ["gst_export_enabled", "GST Register Export"],
                  ["tally_export_enabled", "Tally Voucher Export"],
                  ["ai_sku_suggestions_enabled", "AI SKU Suggestions"],
                ] as const
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center justify-between rounded-md border border-slate-200 p-3"
                >
                  <span className="font-medium text-slate-800">{label}</span>
                  <input
                    type="checkbox"
                    checked={flags[key]}
                    onChange={(e) => setFlags((prev) => ({ ...prev, [key]: e.target.checked }))}
                    className="h-4 w-4 accent-slate-900"
                  />
                </label>
              ))}
            </CardContent>
          </Card>

          <div className="flex justify-end">
            <Button type="button" size="sm" onClick={() => setConfirmOpen(true)}>
              Save Governance Settings
            </Button>
          </div>

          {/* Subscription & Billing Readiness */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-sm font-semibold">Subscription &amp; Billing Readiness</CardTitle>
                  <CardDescription className="text-xs">
                    Architectural readiness for future SaaS plans (no payment gateway or fake billing active)
                  </CardDescription>
                </div>
                <StatusBadge tone="neutral">{data.subscription_readiness.status}</StatusBadge>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <p className="text-slate-600">{data.subscription_readiness.note}</p>
              <div className="grid gap-3 sm:grid-cols-3">
                {data.subscription_readiness.supported_future_plans.map((plan) => (
                  <div key={plan.code} className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                    <div className="font-semibold text-slate-900">{plan.label}</div>
                    <div className="mt-0.5 font-mono text-[11px] text-slate-500">{plan.code}</div>
                    <div className="mt-2 text-slate-600">
                      Monthly cap:{" "}
                      {plan.monthly_invoice_cap !== null
                        ? `${plan.monthly_invoice_cap} invoices`
                        : "Unlimited"}
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* P3: Shop Subscriptions & Quotas */}
          <Card>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-sm font-semibold">Shop Subscriptions &amp; Quotas</CardTitle>
                <CardDescription className="text-xs">
                  Assign Free / Starter / Pro / Enterprise plans, inspect monthly usage, and suspend/reactivate
                </CardDescription>
              </div>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={!subsQuery.data?.items?.length}
                onClick={() =>
                  downloadCsv(
                    "kiranaiq-subscriptions.csv",
                    ["Store ID", "Shop", "Plan", "Status", "Invoices Used", "Invoice Limit", "Staff Used", "Storage MB"],
                    (subsQuery.data?.items ?? []).map((s) => [
                      s.store_id,
                      s.shop_name,
                      s.plan_code,
                      s.status,
                      s.invoices_used,
                      s.monthly_invoice_limit ?? "Unlimited",
                      s.staff_used,
                      s.storage_used_mb,
                    ]),
                  )
                }
              >
                Export CSV
              </Button>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {!subsQuery.data?.items?.length ? (
                <p className="text-xs text-slate-500">No shops found.</p>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Shop</th>
                      <th className="py-2 pr-3">Plan</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 pr-3 text-right">Invoices</th>
                      <th className="py-2 pr-3 text-right">Staff</th>
                      <th className="py-2 pr-3 text-right">Storage</th>
                      <th className="py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {subsQuery.data.items.map((s) => (
                      <tr key={s.store_id}>
                        <td className="py-2 pr-3 font-medium text-slate-900">{s.shop_name}</td>
                        <td className="py-2 pr-3">
                          <select
                            aria-label={`Plan for ${s.shop_name}`}
                            value={s.plan_code}
                            disabled={subMut.isPending}
                            onChange={(e) =>
                              subMut.mutate({ storeId: s.store_id, planCode: e.target.value })
                            }
                            className="h-7 rounded border border-slate-200 bg-white px-2 text-xs"
                          >
                            {(subsQuery.data?.plans ?? []).map((p) => (
                              <option key={p.code} value={p.code}>
                                {p.name}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="py-2 pr-3">
                          <StatusBadge tone={s.status === "ACTIVE" ? "success" : "danger"}>
                            {s.status}
                          </StatusBadge>
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {s.invoices_used} / {s.monthly_invoice_limit ?? "∞"}
                          {s.invoice_usage_pct !== null && s.invoice_usage_pct >= 100 ? (
                            <span className="ml-1.5 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700">
                              At Cap
                            </span>
                          ) : s.warning_80_pct ? (
                            <span className="ml-1.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                              Near Cap
                            </span>
                          ) : null}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {s.staff_used} / {s.max_staff_users ?? "∞"}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {s.storage_used_mb} / {s.storage_limit_mb ?? "∞"} MB
                        </td>
                        <td className="py-2 text-right">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={subMut.isPending}
                            onClick={() =>
                              subMut.mutate({
                                storeId: s.store_id,
                                status: s.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE",
                              })
                            }
                          >
                            {s.status === "ACTIVE" ? "Suspend" : "Reactivate"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          {/* M4: B2B Renewal & Payment Ledger */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">B2B Renewal &amp; Payment Ledger</CardTitle>
              <CardDescription className="text-xs">
                Record manual UPI/bank renewals, GST invoice numbers, and plan validity dates
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid gap-2 sm:grid-cols-6 items-end">
                <div>
                  <label className="mb-1 block font-medium text-slate-700">Shop</label>
                  <select
                    aria-label="Payment Shop"
                    value={payStoreId || subsQuery.data?.items?.[0]?.store_id || ""}
                    onChange={(e) => setPayStoreId(Number(e.target.value))}
                    className="h-8 w-full rounded border border-slate-200 bg-white px-2 text-xs"
                  >
                    {(subsQuery.data?.items ?? []).map((s) => (
                      <option key={s.store_id} value={s.store_id}>
                        {s.shop_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-slate-700">Plan</label>
                  <select
                    aria-label="Payment Plan"
                    value={payPlanCode}
                    onChange={(e) => setPayPlanCode(e.target.value)}
                    className="h-8 w-full rounded border border-slate-200 bg-white px-2 text-xs"
                  >
                    {(subsQuery.data?.plans ?? []).map((p) => (
                      <option key={p.code} value={p.code}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-slate-700">Amount (₹)</label>
                  <Input
                    type="number"
                    min={0}
                    value={payAmountRupees}
                    onChange={(e) => setPayAmountRupees(e.target.value)}
                    className="h-8 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-medium text-slate-700">UTR / Ref</label>
                  <Input
                    placeholder="UPI/UTR ref"
                    value={payRef}
                    onChange={(e) => setPayRef(e.target.value)}
                    className="h-8 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-medium text-slate-700">Valid Until</label>
                  <Input
                    type="date"
                    value={payValidUntil}
                    onChange={(e) => setPayValidUntil(e.target.value)}
                    className="h-8 text-xs"
                  />
                </div>
                <Button
                  type="button"
                  size="sm"
                  disabled={recordPayMut.isPending || !payRef.trim() || !(payStoreId || subsQuery.data?.items?.[0]?.store_id)}
                  onClick={() => recordPayMut.mutate()}
                >
                  {recordPayMut.isPending ? "Saving..." : "Record Payment"}
                </Button>
              </div>
              {!!paymentsQuery.data?.length && (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Shop</th>
                        <th className="py-2 pr-3">Plan</th>
                        <th className="py-2 pr-3 text-right">Amount</th>
                        <th className="py-2 pr-3">Reference</th>
                        <th className="py-2">Valid Until</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {paymentsQuery.data.map((p) => (
                        <tr key={p.id}>
                          <td className="py-2 pr-3 font-medium text-slate-900">{p.shop_name}</td>
                          <td className="py-2 pr-3 font-mono">{p.plan_code}</td>
                          <td className="py-2 pr-3 text-right font-mono">₹{(p.amount_paise / 100).toFixed(2)}</td>
                          <td className="py-2 pr-3 font-mono text-slate-600">{p.payment_reference}</td>
                          <td className="py-2 font-mono text-slate-600">{p.valid_until}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>

          {/* P3: Onboarding Health Score */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Shop Onboarding Health Score</CardTitle>
              <CardDescription className="text-xs">
                Explainable 0–100 score: active shop (+20), first upload (+20), first posted (+25), &gt;=5 SKUs (+15), Telegram (+20)
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {!onboardingQuery.data?.items?.length ? (
                <p className="text-xs text-slate-500">No onboarding records yet.</p>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Shop</th>
                      <th className="py-2 pr-3 text-right">Score</th>
                      <th className="py-2 pr-3 text-right">1st Upload (h)</th>
                      <th className="py-2 pr-3 text-right">1st Posted (h)</th>
                      <th className="py-2 pr-3 text-right">SKUs</th>
                      <th className="py-2 pr-3">Telegram</th>
                      <th className="py-2">Breakdown</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {onboardingQuery.data.items.map((ob) => (
                      <tr key={ob.store_id}>
                        <td className="py-2 pr-3 font-medium text-slate-900">{ob.shop_name}</td>
                        <td className="py-2 pr-3 text-right font-mono font-semibold">
                          <StatusBadge
                            tone={
                              ob.health_score >= 80
                                ? "success"
                                : ob.health_score >= 40
                                  ? "warning"
                                  : "danger"
                            }
                          >
                            {ob.health_score}/100
                          </StatusBadge>
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {ob.hours_to_first_upload ?? "—"}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {ob.hours_to_first_posted ?? "—"}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono">{ob.product_count}</td>
                        <td className="py-2 pr-3">
                          <StatusBadge tone={ob.telegram_connected ? "success" : "neutral"}>
                            {ob.telegram_connected ? "Linked" : "Pending"}
                          </StatusBadge>
                        </td>
                        <td className="py-2 text-[11px] text-slate-500">
                          {ob.score_breakdown.join(", ") || "No milestones yet"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      <ConfirmActionModal
        open={confirmOpen}
        title="Apply Platform Governance Changes?"
        description={
          maintenanceMode
            ? "Maintenance Mode is ENABLED. Shop Owner and Staff API requests will receive HTTP 503 until disabled."
            : "Updates platform configuration and records an audited event."
        }
        confirmLabel="Apply Settings"
        confirmTone={maintenanceMode ? "danger" : "primary"}
        pending={saveMut.isPending}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => saveMut.mutate()}
      />
    </div>
  );
}
