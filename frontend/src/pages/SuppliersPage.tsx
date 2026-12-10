import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Eye, Pencil, Plus, Search, X } from "lucide-react";
import { catalogApi } from "@/lib/api";
import { isValidGstin } from "@/lib/gstin";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import type { SupplierManage } from "@/types/procurement";

export function SuppliersPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [showInactive, setShowInactive] = useState(false);

  const [modalSupplier, setModalSupplier] = useState<SupplierManage | "new" | null>(null);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [gstin, setGstin] = useState("");
  const [creditDays, setCreditDays] = useState("0");
  const [isActive, setIsActive] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [detailSupplierId, setDetailSupplierId] = useState<number | null>(null);

  const suppliersQuery = useQuery({
    queryKey: ["suppliers-manage", search, showInactive],
    queryFn: () => catalogApi.listSuppliersManage({ search, activeOnly: !showInactive }),
  });

  const detailQuery = useQuery({
    queryKey: ["supplier-detail", detailSupplierId],
    queryFn: () => catalogApi.getSupplierDetail(detailSupplierId!),
    enabled: detailSupplierId !== null,
  });

  function openCreate() {
    setFormError(null);
    setModalSupplier("new");
    setName("");
    setPhone("");
    setGstin("");
    setCreditDays("0");
    setIsActive(true);
  }

  function openEdit(s: SupplierManage) {
    setFormError(null);
    setModalSupplier(s);
    setName(s.name);
    setPhone(s.phone ?? "");
    setGstin(s.gstin ?? "");
    setCreditDays(String(s.credit_days ?? 0));
    setIsActive(s.is_active);
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      const parsedCreditDays = Math.max(
        0,
        Math.min(365, Number.parseInt(creditDays || "0", 10) || 0),
      );
      if (modalSupplier === "new") {
        return catalogApi.createSupplier({
          name,
          phone: phone.trim() || undefined,
          gstin: gstin.trim() || undefined,
          credit_days: parsedCreditDays,
        });
      }
      if (modalSupplier && typeof modalSupplier === "object") {
        return catalogApi.updateSupplier(modalSupplier.id, {
          name,
          phone: phone.trim(),
          gstin: gstin.trim(),
          credit_days: parsedCreditDays,
          is_active: isActive,
        });
      }
      return Promise.reject(new Error("Invalid form state"));
    },
    onSuccess: (saved) => {
      setModalSupplier(null);
      setNotice(`Saved supplier ${saved.name}.`);
      void queryClient.invalidateQueries({ queryKey: ["suppliers-manage"] });
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
      if (detailSupplierId === saved.id) {
        void queryClient.invalidateQueries({ queryKey: ["supplier-detail", saved.id] });
      }
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to save supplier.");
    },
  });

  const items = suppliersQuery.data ?? [];

  return (
    <div>
      <PageHeader
        title="Suppliers"
        actions={
          <Button
            className="h-9 bg-[#14532D] px-3.5 text-xs hover:bg-[#166534]"
            onClick={openCreate}
          >
            <Plus className="h-3.5 w-3.5" />
            New Supplier
          </Button>
        }
      />

      {notice && (
        <div
          role="status"
          className="mb-4 flex items-center justify-between rounded-md border border-emerald-200 bg-[#F0FDF4] px-4 py-2 text-xs text-[#14532D]"
        >
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="font-medium underline">
            Dismiss
          </button>
        </div>
      )}

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search supplier, GSTIN, phone..."
              className="h-9 pl-8 text-xs"
            />
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={showInactive}
              onChange={(e) => setShowInactive(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 accent-[#14532D]"
            />
            Show inactive suppliers
          </label>
        </div>

        <DataTableContainer>
          <thead>
            <DataTableHeaderRow>
              <th className="px-5 py-3">Supplier Name</th>
              <th className="px-4 py-3">Contact &amp; GSTIN</th>
              <th className="px-4 py-3 text-right">Verified Bills</th>
              <th className="px-4 py-3 text-right">Ledger Rows</th>
              <th className="px-4 py-3 text-right">Total Spend (INR)</th>
              <th className="px-4 py-3 text-right">Khata Due</th>
              <th className="px-4 py-3">Last Purchase</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-5 py-3 text-right">Actions</th>
            </DataTableHeaderRow>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((s) => (
              <tr key={s.id} className="hover:bg-slate-50/70">
                <td className="px-5 py-3.5 font-medium text-slate-900">{s.name}</td>
                <td className="px-4 py-3.5">
                  <div className="text-xs text-slate-700">{s.phone ?? "—"}</div>
                  <div className="flex items-center gap-1.5 font-mono text-[11px] text-slate-500">
                    <span>{s.gstin ?? "No GSTIN"}</span>
                    {s.gstin && (
                      <span
                        className={`rounded px-1 py-0.2 text-[10px] font-medium ${
                          isValidGstin(s.gstin)
                            ? "bg-emerald-50 text-[#14532D]"
                            : "bg-amber-50 text-amber-700"
                        }`}
                      >
                        {isValidGstin(s.gstin) ? "Valid" : "Check"}
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-700">
                  {s.verified_invoices_count}
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-700">
                  {s.verified_purchases_count}
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs font-semibold text-slate-900">
                  {formatInrFromPaise(s.total_spend_paise)}
                </td>
                <td className="px-4 py-3.5 text-right">
                  <div className="font-mono text-xs font-semibold text-amber-700">
                    {(s.outstanding_paise ?? 0) > 0 ? formatInrFromPaise(s.outstanding_paise ?? 0) : "—"}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {(s.credit_days ?? 0) > 0 ? `Net ${s.credit_days}d` : "Cash"}
                  </div>
                </td>
                <td className="px-4 py-3.5 text-xs text-slate-600">
                  {formatShortDate(s.last_purchase_date)}
                </td>
                <td className="px-4 py-3.5">
                  <StatusBadge tone={s.is_active ? "success" : "neutral"} withDot>
                    {s.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </td>
                <td className="px-5 py-3.5 text-right">
                  <div className="inline-flex items-center gap-1.5">
                    {(s.outstanding_paise ?? 0) > 0 && (
                      <a
                        href={`https://wa.me/${(s.phone ?? "").replace(/\D/g, "")}?text=${encodeURIComponent(
                          `Namaste ${s.name}, pending Khata balance is ${formatInrFromPaise(s.outstanding_paise ?? 0)}.`,
                        )}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex h-7 items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 text-xs font-medium text-[#14532D] hover:bg-emerald-100"
                      >
                        WhatsApp
                      </a>
                    )}
                    <Button
                      variant="outline"
                      className="h-7 px-2.5 text-xs"
                      onClick={() => setDetailSupplierId(s.id)}
                    >
                      <Eye className="h-3 w-3" />
                      History
                    </Button>
                    <Button
                      variant="outline"
                      className="h-7 px-2.5 text-xs"
                      onClick={() => openEdit(s)}
                    >
                      <Pencil className="h-3 w-3" />
                      Edit
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
            {!suppliersQuery.isLoading && items.length === 0 && (
              <tr>
                <td colSpan={8}>
                  <EmptyState
                    icon={Building2}
                    title="No suppliers recorded"
                    description="Suppliers are added automatically on invoice approval or created manually here."
                    action={
                      <Button
                        className="h-8 bg-[#14532D] px-3 text-xs hover:bg-[#166534]"
                        onClick={openCreate}
                      >
                        <Plus className="h-3.5 w-3.5" />
                        Add Supplier
                      </Button>
                    }
                  />
                </td>
              </tr>
            )}
          </tbody>
        </DataTableContainer>
      </Card>

      {/* Supplier History Drawer / Modal */}
      {detailSupplierId !== null && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="supplier-history-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 id="supplier-history-title" className="text-base font-semibold text-slate-900">
                  {detailQuery.data?.name ?? "Supplier Purchase History"}
                </h2>
                <p className="text-xs text-slate-500">
                  {detailQuery.data
                    ? `${detailQuery.data.verified_invoices_count} verified invoices · ${formatInrFromPaise(detailQuery.data.total_spend_paise)} total spend`
                    : "Loading supplier ledger..."}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close supplier history"
                onClick={() => setDetailSupplierId(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {detailQuery.data && (
              <div className="space-y-5">
                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Recent Verified Invoices
                  </h3>
                  {detailQuery.data.recent_invoices.length === 0 ? (
                    <p className="text-xs text-slate-500">No verified invoices yet.</p>
                  ) : (
                    <div className="divide-y divide-slate-100 rounded border border-slate-200 text-xs">
                      {detailQuery.data.recent_invoices.map((inv) => (
                        <div key={inv.id} className="flex items-center justify-between px-3 py-2">
                          <div>
                            <Link
                              to={`/invoices/${inv.id}`}
                              className="font-mono font-medium text-[#14532D] hover:underline"
                            >
                              {inv.invoice_number ?? inv.invoice_uid}
                            </Link>
                            <span className="ml-2 text-slate-500">
                              {formatShortDate(inv.invoice_date)}
                            </span>
                          </div>
                          <span className="font-mono font-medium text-slate-900">
                            {inv.total_paise !== null ? formatInrFromPaise(inv.total_paise) : "—"}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Recent Purchased Items
                  </h3>
                  {detailQuery.data.recent_purchases.length === 0 ? (
                    <p className="text-xs text-slate-500">No verified ledger items yet.</p>
                  ) : (
                    <div className="overflow-x-auto rounded border border-slate-200">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-slate-100 bg-slate-50 text-[11px] text-slate-500">
                            <th className="px-3 py-2">Date</th>
                            <th className="px-3 py-2">Product</th>
                            <th className="px-3 py-2 text-right">Qty</th>
                            <th className="px-3 py-2 text-right">Net Amt</th>
                            <th className="px-3 py-2 text-right">Unit Rate</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {detailQuery.data.recent_purchases.map((p) => (
                            <tr key={p.id}>
                              <td className="px-3 py-2 text-slate-600">
                                {formatShortDate(p.purchase_date)}
                              </td>
                              <td className="px-3 py-2 font-medium text-slate-900">
                                {p.product_name} ({p.pack_size_label})
                              </td>
                              <td className="px-3 py-2 text-right font-mono">
                                {p.quantity} {p.unit}
                              </td>
                              <td className="px-3 py-2 text-right font-mono">
                                {formatInrFromPaise(p.net_amount_paise)}
                              </td>
                              <td className="px-3 py-2 text-right font-mono font-semibold text-[#14532D]">
                                {formatInrFromPaise(p.normalized_unit_price_paise)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Create / Edit Supplier Modal */}
      {modalSupplier !== null && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="supplier-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 id="supplier-modal-title" className="text-base font-semibold text-slate-900">
                {modalSupplier === "new" ? "New Supplier" : "Edit Supplier"}
              </h2>
              <button
                type="button"
                aria-label="Close supplier modal"
                onClick={() => setModalSupplier(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {formError && (
              <div
                role="alert"
                className="mb-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
              >
                {formError}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                setFormError(null);
                saveMutation.mutate();
              }}
              className="space-y-3"
            >
              <div>
                <label htmlFor="sup-name" className="mb-1 block text-xs font-medium text-slate-600">
                  Distributor / Supplier Name
                </label>
                <Input
                  id="sup-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Shree Ganesh Agencies"
                  required
                />
              </div>
              <div>
                <label htmlFor="sup-phone" className="mb-1 block text-xs font-medium text-slate-600">
                  Phone (Optional)
                </label>
                <Input
                  id="sup-phone"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="9876543210"
                />
              </div>
              <div>
                <label htmlFor="sup-gstin" className="mb-1 block text-xs font-medium text-slate-600">
                  GSTIN (Optional)
                </label>
                <Input
                  id="sup-gstin"
                  value={gstin}
                  onChange={(e) => setGstin(e.target.value)}
                  placeholder="27AABCS1429B1Z5"
                />
              </div>
              <div>
                <label htmlFor="sup-credit-days" className="mb-1 block text-xs font-medium text-slate-600">
                  Credit Terms (Days)
                </label>
                <Input
                  id="sup-credit-days"
                  type="number"
                  min={0}
                  max={365}
                  value={creditDays}
                  onChange={(e) => setCreditDays(e.target.value)}
                  placeholder="0 (Cash) or 7, 15, 30"
                />
              </div>

              {modalSupplier !== "new" && (
                <label className="inline-flex items-center gap-2 pt-1 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={isActive}
                    onChange={(e) => setIsActive(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 accent-[#14532D]"
                  />
                  Supplier active
                </label>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <Button variant="outline" onClick={() => setModalSupplier(null)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  className="bg-[#14532D] hover:bg-[#166534]"
                  disabled={saveMutation.isPending}
                >
                  Save Supplier
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
