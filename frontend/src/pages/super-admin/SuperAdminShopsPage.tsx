import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { ApiError, superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import type { ShopSummary } from "@/types/superAdmin";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { useToast } from "@/components/ui/toast";

const PAGE_SIZE = 20;

export function SuperAdminShopsPage() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"ALL" | "ACTIVE" | "INACTIVE">("ALL");
  const [page, setPage] = useState(0);
  const [confirmTarget, setConfirmTarget] = useState<ShopSummary | null>(null);

  const shopsQuery = useQuery({
    queryKey: ["super-admin", "shops", search, statusFilter, page],
    queryFn: () =>
      superAdminApi.listShops({
        search: search || undefined,
        status: statusFilter,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: number; isActive: boolean }) =>
      superAdminApi.updateShopStatus(id, isActive),
    onSuccess: (updated) => {
      setConfirmTarget(null);
      toast.success(
        `Shop "${updated.name}" ${updated.is_active ? "activated" : "deactivated"}.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["super-admin"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to update shop status.");
    },
  });

  const items = shopsQuery.data?.items ?? [];
  const total = shopsQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <PageHeader
        title="Shops Management"
        subtitle="Inspect registered kirana stores, usage volume, and tenant activation status."
      />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => {
                setPage(0);
                setSearch(e.target.value);
              }}
              placeholder="Search shop, owner, email..."
              className="h-9 pl-8 text-xs"
            />
          </div>

          <div className="flex items-center gap-1.5">
            {(["ALL", "ACTIVE", "INACTIVE"] as const).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => {
                  setPage(0);
                  setStatusFilter(st);
                }}
                className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                  statusFilter === st
                    ? "bg-[#14532D] text-white"
                    : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                <th className="px-4 py-2.5">Shop</th>
                <th className="px-4 py-2.5">Owner</th>
                <th className="px-4 py-2.5">Registered</th>
                <th className="px-4 py-2.5 text-right">Invoices</th>
                <th className="px-4 py-2.5 text-right">SKUs / Suppliers</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shopsQuery.isLoading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    Loading shops...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No shops match the current filters.
                  </td>
                </tr>
              ) : (
                items.map((shop) => (
                  <tr key={shop.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3 font-medium text-slate-900">
                      <Link
                        to={`/super-admin/shops/${shop.id}`}
                        className="text-[#14532D] hover:underline"
                      >
                        {shop.name}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-800">{shop.owner_name}</div>
                      {shop.owner_email && (
                        <div className="text-[11px] text-slate-400">{shop.owner_email}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-500">{formatShortDate(shop.created_at)}</td>
                    <td className="px-4 py-3 text-right font-mono">
                      {shop.invoice_count}{" "}
                      <span className="text-[10px] text-slate-400">
                        ({shop.posted_invoice_count} posted)
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-600">
                      {shop.product_count} / {shop.supplier_count}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge tone={shop.is_active ? "success" : "danger"} withDot>
                        {shop.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => setConfirmTarget(shop)}
                      >
                        {shop.is_active ? "Deactivate" : "Activate"}
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <span>
            Showing {items.length} of {total} shops
          </span>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              Previous
            </Button>
            <span>
              Page {page + 1} / {totalPages}
            </span>
            <Button
              size="sm"
              variant="outline"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>

      {confirmTarget && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-xl">
            <h3 className="text-sm font-semibold text-slate-900">
              {confirmTarget.is_active ? "Deactivate Shop" : "Activate Shop"}
            </h3>
            <p className="mt-2 text-xs text-slate-600">
              {confirmTarget.is_active
                ? `Deactivating "${confirmTarget.name}" will immediately revoke active sessions for its owner and staff.`
                : `Activating "${confirmTarget.name}" will restore login access for its accounts.`}
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setConfirmTarget(null)}>
                Cancel
              </Button>
              <Button
                size="sm"
                className={
                  confirmTarget.is_active
                    ? "bg-rose-600 hover:bg-rose-700"
                    : "bg-[#14532D] hover:bg-[#166534]"
                }
                disabled={toggleMutation.isPending}
                onClick={() =>
                  toggleMutation.mutate({
                    id: confirmTarget.id,
                    isActive: !confirmTarget.is_active,
                  })
                }
              >
                {confirmTarget.is_active ? "Confirm Deactivate" : "Confirm Activate"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
