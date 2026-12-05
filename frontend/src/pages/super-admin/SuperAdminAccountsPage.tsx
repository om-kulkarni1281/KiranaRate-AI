import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { ApiError, superAdminApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import type { PlatformAccount } from "@/types/superAdmin";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { useToast } from "@/components/ui/toast";

const PAGE_SIZE = 20;

export function SuperAdminAccountsPage() {
  const { user: currentUser } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [page, setPage] = useState(0);
  const [confirmTarget, setConfirmTarget] = useState<PlatformAccount | null>(null);

  const accountsQuery = useQuery({
    queryKey: ["super-admin", "accounts", search, roleFilter, statusFilter, page],
    queryFn: () =>
      superAdminApi.listAccounts({
        search: search || undefined,
        role: roleFilter,
        status: statusFilter,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: number; isActive: boolean }) =>
      superAdminApi.updateAccountStatus(id, isActive),
    onSuccess: (updated) => {
      setConfirmTarget(null);
      toast.success(
        `Account @${updated.username} ${updated.is_active ? "reactivated" : "suspended"}.`,
      );
      void queryClient.invalidateQueries({ queryKey: ["super-admin"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to update account status.");
    },
  });

  const items = accountsQuery.data?.items ?? [];
  const total = accountsQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <PageHeader
        title="Accounts"
        subtitle="Manage registered shop owners, staff, and platform accounts safely."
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
              placeholder="Search username, email, name..."
              className="h-9 pl-8 text-xs"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => {
                setPage(0);
                setRoleFilter(e.target.value);
              }}
              className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
            >
              <option value="ALL">All Roles</option>
              <option value="STORE_OWNER">Store Owner</option>
              <option value="ADMIN">Admin</option>
              <option value="STAFF">Staff</option>
              <option value="SUPER_ADMIN">Super Admin</option>
            </select>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setPage(0);
                setStatusFilter(e.target.value);
              }}
              className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
            >
              <option value="ALL">All Statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="SUSPENDED">Suspended</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                <th className="px-4 py-2.5">Account</th>
                <th className="px-4 py-2.5">Shop</th>
                <th className="px-4 py-2.5">Role</th>
                <th className="px-4 py-2.5">Created</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {accountsQuery.isLoading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    Loading accounts...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No accounts found.
                  </td>
                </tr>
              ) : (
                items.map((acc) => {
                  const isSelf = acc.id === currentUser?.id;
                  return (
                    <tr key={acc.id} className="hover:bg-slate-50/60">
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">
                          {acc.owner_name || acc.username}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          @{acc.username} · {acc.email}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{acc.shop_name ?? "Platform"}</td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-700">{acc.role}</td>
                      <td className="px-4 py-3 text-slate-500">{formatShortDate(acc.created_at)}</td>
                      <td className="px-4 py-3">
                        <StatusBadge tone={acc.is_active ? "success" : "danger"} withDot>
                          {acc.is_active ? "Active" : "Suspended"}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isSelf}
                          onClick={() => setConfirmTarget(acc)}
                        >
                          {acc.is_active ? "Suspend" : "Reactivate"}
                        </Button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <span>
            Showing {items.length} of {total} accounts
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
              {confirmTarget.is_active ? "Suspend Account" : "Reactivate Account"}
            </h3>
            <p className="mt-2 text-xs text-slate-600">
              {confirmTarget.is_active
                ? `Suspending @${confirmTarget.username} will immediately revoke active sessions.`
                : `Reactivating @${confirmTarget.username} will restore login access.`}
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
                Confirm
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
