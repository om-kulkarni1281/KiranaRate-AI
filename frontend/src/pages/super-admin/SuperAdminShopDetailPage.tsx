import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Eye } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { ApiError, superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { useToast } from "@/components/ui/toast";

export function SuperAdminShopDetailPage() {
  const { shopId } = useParams();
  const numericId = Number(shopId);
  const navigate = useNavigate();
  const { refreshStatus } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [confirmOpen, setConfirmOpen] = useState(false);

  const detailQuery = useQuery({
    queryKey: ["super-admin", "shop", numericId],
    queryFn: () => superAdminApi.getShopDetail(numericId),
    enabled: Number.isFinite(numericId) && numericId > 0,
  });

  const toggleMutation = useMutation({
    mutationFn: (nextActive: boolean) => superAdminApi.updateShopStatus(numericId, nextActive),
    onSuccess: (updated) => {
      setConfirmOpen(false);
      toast.success(`Shop "${updated.name}" ${updated.is_active ? "activated" : "deactivated"}.`);
      void queryClient.invalidateQueries({ queryKey: ["super-admin"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to update shop status.");
    },
  });

  const impersonateMut = useMutation({
    mutationFn: () => superAdminApi.impersonateShop(numericId),
    onSuccess: async (res) => {
      await refreshStatus();
      toast.success(`Viewing ${res.store_name} in read-only support mode.`);
      navigate("/");
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to start support view.");
    },
  });

  const shop = detailQuery.data;

  return (
    <div>
      <PageHeader
        title={shop ? shop.name : "Shop Details"}
        actions={
          <div className="flex items-center gap-2">
            <Link
              to="/super-admin/shops"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              All Shops
            </Link>
            {shop && (
              <>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={impersonateMut.isPending}
                  onClick={() => impersonateMut.mutate()}
                >
                  <Eye className="mr-1.5 h-3.5 w-3.5" />
                  View as Shop
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setConfirmOpen(true)}
                >
                  {shop.is_active ? "Deactivate Shop" : "Activate Shop"}
                </Button>
              </>
            )}
          </div>
        }
      />

      {detailQuery.isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading shop details...
        </div>
      ) : !shop ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
          Shop not found.
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Shop &amp; Owner</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5 text-xs">
                <div>
                  <span className="text-slate-500">Owner:</span>{" "}
                  <span className="font-medium text-slate-900">{shop.owner_name}</span>
                </div>
                <div>
                  <span className="text-slate-500">Username:</span>{" "}
                  <span className="font-mono text-slate-800">{shop.owner_username ?? "—"}</span>
                </div>
                <div>
                  <span className="text-slate-500">Email:</span>{" "}
                  <span className="text-slate-800">{shop.owner_email ?? "—"}</span>
                </div>
                <div>
                  <span className="text-slate-500">Registered:</span>{" "}
                  <span className="text-slate-800">{formatShortDate(shop.created_at)}</span>
                </div>
                <div className="pt-1">
                  <StatusBadge tone={shop.is_active ? "success" : "danger"} withDot>
                    {shop.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Platform Usage</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5 text-xs">
                <div>
                  <span className="text-slate-500">Total Invoices:</span>{" "}
                  <span className="font-mono font-semibold text-slate-900">{shop.invoice_count}</span>
                </div>
                <div>
                  <span className="text-slate-500">Posted:</span>{" "}
                  <span className="font-mono text-slate-800">{shop.posted_invoice_count}</span> ·{" "}
                  <span className="text-slate-500">Failed:</span>{" "}
                  <span className="font-mono text-rose-700">
                    {shop.invoice_status_counts.SCAN_FAILED ?? 0}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">Products / Suppliers:</span>{" "}
                  <span className="font-mono text-slate-800">
                    {shop.product_count} / {shop.supplier_count}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">Staff Accounts:</span>{" "}
                  <span className="font-mono text-slate-800">{shop.staff_count}</span>
                </div>
                <div>
                  <span className="text-slate-500">AI Tokens Used:</span>{" "}
                  <span className="font-mono text-slate-800">
                    {(shop.ai_total_tokens ?? 0).toLocaleString()}
                  </span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Integrations</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-600">Telegram Alerts</span>
                  <StatusBadge tone={shop.telegram_connected ? "success" : "neutral"} withDot>
                    {shop.telegram_connected ? "Linked" : "Not linked"}
                  </StatusBadge>
                </div>
                {shop.telegram_chat_masked && (
                  <div className="font-mono text-[11px] text-slate-500">
                    Chat ID: {shop.telegram_chat_masked}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-semibold">Recent Shop Events</CardTitle>
              <CardDescription className="text-xs">
                Metadata-only audit log for this shop (no private invoice contents exposed).
              </CardDescription>
            </CardHeader>
            <CardContent>
              {shop.recent_events.length === 0 ? (
                <p className="text-xs text-slate-500">No events recorded for this shop.</p>
              ) : (
                <div className="divide-y divide-slate-100 text-xs">
                  {shop.recent_events.map((ev) => (
                    <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                      <div>
                        <span className="font-mono font-medium text-slate-900">{ev.event_type}</span>
                        {ev.actor_username && (
                          <span className="ml-2 text-slate-500">@{ev.actor_username}</span>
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
        </div>
      )}

      {confirmOpen && shop && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-xl">
            <h3 className="text-sm font-semibold text-slate-900">
              {shop.is_active ? "Deactivate Shop" : "Activate Shop"}
            </h3>
            <p className="mt-2 text-xs text-slate-600">
              {shop.is_active
                ? `Deactivating "${shop.name}" will immediately revoke all active user sessions for this shop.`
                : `Activating "${shop.name}" will restore access for its users.`}
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setConfirmOpen(false)}>
                Cancel
              </Button>
              <Button
                size="sm"
                className={
                  shop.is_active ? "bg-rose-600 hover:bg-rose-700" : "bg-[#14532D] hover:bg-[#166534]"
                }
                disabled={toggleMutation.isPending}
                onClick={() => toggleMutation.mutate(!shop.is_active)}
              >
                Confirm
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
