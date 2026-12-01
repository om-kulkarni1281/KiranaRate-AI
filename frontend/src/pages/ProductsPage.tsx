import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link2, Package, Pencil, Plus, Search, X } from "lucide-react";
import { catalogApi } from "@/lib/api";
import { formatInrFromPaise } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import type { ProductManage } from "@/types/procurement";

export function ProductsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [showInactive, setShowInactive] = useState(false);

  const [modalProduct, setModalProduct] = useState<ProductManage | "new" | null>(null);
  const [skuCode, setSkuCode] = useState("");
  const [name, setName] = useState("");
  const [brand, setBrand] = useState("");
  const [category, setCategory] = useState("");
  const [packLabel, setPackLabel] = useState("");
  const [packValue, setPackValue] = useState("1");
  const [packUnit, setPackUnit] = useState("kg");
  const [isActive, setIsActive] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);

  const [mapModalOpen, setMapModalOpen] = useState(false);
  const [selectedLineIds, setSelectedLineIds] = useState<number[]>([]);
  const [targetProductId, setTargetProductId] = useState<string>("");
  const [notice, setNotice] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: ["products-manage", search, categoryFilter, showInactive],
    queryFn: () =>
      catalogApi.listProductsManage({
        search,
        category: categoryFilter,
        activeOnly: !showInactive,
      }),
  });

  const unmappedQuery = useQuery({
    queryKey: ["unmapped-raw-lines"],
    queryFn: catalogApi.listUnmappedLines,
    enabled: mapModalOpen,
  });

  const categories = useMemo(() => {
    const vals = new Set<string>();
    for (const p of productsQuery.data ?? []) {
      if (p.category) vals.add(p.category);
    }
    return Array.from(vals).sort();
  }, [productsQuery.data]);

  function openCreate() {
    setFormError(null);
    setModalProduct("new");
    setSkuCode("");
    setName("");
    setBrand("");
    setCategory("");
    setPackLabel("");
    setPackValue("1");
    setPackUnit("kg");
    setIsActive(true);
  }

  function openEdit(p: ProductManage) {
    setFormError(null);
    setModalProduct(p);
    setSkuCode(p.sku_code);
    setName(p.name);
    setBrand(p.brand ?? "");
    setCategory(p.category ?? "");
    setPackLabel(p.pack_size_label);
    setPackValue(String(p.pack_value));
    setPackUnit(p.pack_unit);
    setIsActive(p.is_active);
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      if (modalProduct === "new") {
        return catalogApi.createProduct({
          sku_code: skuCode.trim() || undefined,
          name,
          brand: brand.trim() || undefined,
          category: category.trim() || undefined,
          pack_size_label: packLabel,
          pack_value: packValue,
          pack_unit: packUnit,
        });
      }
      if (modalProduct && typeof modalProduct === "object") {
        return catalogApi.updateProduct(modalProduct.id, {
          sku_code: skuCode.trim(),
          name,
          brand: brand.trim(),
          category: category.trim(),
          pack_size_label: packLabel,
          pack_value: packValue,
          pack_unit: packUnit,
          is_active: isActive,
        });
      }
      return Promise.reject(new Error("Invalid form state"));
    },
    onSuccess: (saved) => {
      setModalProduct(null);
      setNotice(`Saved SKU ${saved.sku_code} (${saved.name}).`);
      void queryClient.invalidateQueries({ queryKey: ["products-manage"] });
      void queryClient.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to save product.");
    },
  });

  const mapMutation = useMutation({
    mutationFn: () => catalogApi.mapRawLines(Number(targetProductId), selectedLineIds),
    onSuccess: (res) => {
      setMapModalOpen(false);
      setSelectedLineIds([]);
      setNotice(`Mapped ${res.mapped_count} raw invoice line(s) to canonical SKU.`);
      void queryClient.invalidateQueries({ queryKey: ["products-manage"] });
      void queryClient.invalidateQueries({ queryKey: ["unmapped-raw-lines"] });
    },
  });

  function handleSaveSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    saveMutation.mutate();
  }

  const items = productsQuery.data ?? [];

  return (
    <div>
      <PageHeader
        title="Products"
        subtitle="Canonical store SKU catalog with normalized pack units and raw invoice mappings."
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              className="h-9 px-3 text-xs"
              onClick={() => {
                setSelectedLineIds([]);
                setTargetProductId("");
                setMapModalOpen(true);
              }}
            >
              <Link2 className="h-3.5 w-3.5" />
              Map Raw Lines
            </Button>
            <Button
              className="h-9 bg-[#14532D] px-3.5 text-xs hover:bg-[#166534]"
              onClick={openCreate}
            >
              <Plus className="h-3.5 w-3.5" />
              New Product
            </Button>
          </div>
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
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative w-64">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search SKU, name, brand..."
                className="h-9 pl-8 text-xs"
              />
            </div>

            <select
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-700"
            >
              <option value="ALL">All Categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={showInactive}
              onChange={(e) => setShowInactive(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 accent-[#14532D]"
            />
            Show inactive SKUs
          </label>
        </div>

        <DataTableContainer>
          <thead>
            <DataTableHeaderRow>
              <th className="px-5 py-3">SKU &amp; Product</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3">Pack &amp; Canonical Unit</th>
              <th className="px-4 py-3">Mapped Invoice Labels</th>
              <th className="px-4 py-3 text-right">Purchases</th>
              <th className="px-4 py-3 text-right">Latest Rate</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-5 py-3 text-right">Edit</th>
            </DataTableHeaderRow>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((p) => (
              <tr key={p.id} className="hover:bg-slate-50/70">
                <td className="px-5 py-3.5">
                  <div className="font-medium text-slate-900">{p.name}</div>
                  <div className="font-mono text-[11px] text-slate-500">
                    {p.sku_code}
                    {p.brand ? ` · ${p.brand}` : ""}
                  </div>
                </td>
                <td className="px-4 py-3.5 text-xs text-slate-600">{p.category ?? "Uncategorized"}</td>
                <td className="px-4 py-3.5">
                  <div className="text-xs font-medium text-slate-800">{p.pack_size_label}</div>
                  <div className="font-mono text-[11px] text-slate-500">
                    key: {p.canonical_unit_key}
                  </div>
                </td>
                <td className="px-4 py-3.5">
                  {p.mapped_raw_descriptions.length === 0 ? (
                    <span className="text-xs text-slate-400">None mapped</span>
                  ) : (
                    <div className="flex flex-wrap gap-1">
                      {p.mapped_raw_descriptions.slice(0, 2).map((raw) => (
                        <span
                          key={raw}
                          className="max-w-[180px] truncate rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600"
                          title={raw}
                        >
                          {raw}
                        </span>
                      ))}
                      {p.mapped_raw_descriptions.length > 2 && (
                        <span className="text-[10px] text-slate-500">
                          +{p.mapped_raw_descriptions.length - 2} more
                        </span>
                      )}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-700">
                  {p.purchase_count}
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs font-medium text-slate-900">
                  {p.latest_unit_price_paise !== null
                    ? formatInrFromPaise(p.latest_unit_price_paise)
                    : "—"}
                </td>
                <td className="px-4 py-3.5">
                  <StatusBadge tone={p.is_active ? "success" : "neutral"} withDot>
                    {p.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </td>
                <td className="px-5 py-3.5 text-right">
                  <Button
                    variant="outline"
                    className="h-7 px-2.5 text-xs"
                    onClick={() => openEdit(p)}
                  >
                    <Pencil className="h-3 w-3" />
                    Edit
                  </Button>
                </td>
              </tr>
            ))}
            {!productsQuery.isLoading && items.length === 0 && (
              <tr>
                <td colSpan={8}>
                  <EmptyState
                    icon={Package}
                    title="No canonical products found"
                    description="Create canonical store SKUs with exact pack units for price intelligence and verification."
                    action={
                      <Button
                        className="h-8 bg-[#14532D] px-3 text-xs hover:bg-[#166534]"
                        onClick={openCreate}
                      >
                        <Plus className="h-3.5 w-3.5" />
                        Add First Product
                      </Button>
                    }
                  />
                </td>
              </tr>
            )}
          </tbody>
        </DataTableContainer>
      </Card>

      {/* Create / Edit Product Modal */}
      {modalProduct !== null && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="product-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 id="product-modal-title" className="text-base font-semibold text-slate-900">
                {modalProduct === "new" ? "New Canonical Product" : "Edit Product"}
              </h2>
              <button
                type="button"
                aria-label="Close product modal"
                onClick={() => setModalProduct(null)}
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

            <form onSubmit={handleSaveSubmit} className="space-y-3">
              <div>
                <label htmlFor="prod-name" className="mb-1 block text-xs font-medium text-slate-600">
                  Product Name
                </label>
                <Input
                  id="prod-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aashirvaad Shudh Chakki Atta"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label htmlFor="prod-sku" className="mb-1 block text-xs font-medium text-slate-600">
                    SKU Code (Optional)
                  </label>
                  <Input
                    id="prod-sku"
                    value={skuCode}
                    onChange={(e) => setSkuCode(e.target.value)}
                    placeholder="ASH-ATTA-10KG"
                  />
                </div>
                <div>
                  <label htmlFor="prod-cat" className="mb-1 block text-xs font-medium text-slate-600">
                    Category
                  </label>
                  <Input
                    id="prod-cat"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="Staples / Oils / Snacks"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="prod-brand" className="mb-1 block text-xs font-medium text-slate-600">
                  Brand (Optional)
                </label>
                <Input
                  id="prod-brand"
                  value={brand}
                  onChange={(e) => setBrand(e.target.value)}
                  placeholder="ITC / Parle / Fortune"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label htmlFor="prod-pack-label" className="mb-1 block text-xs font-medium text-slate-600">
                    Pack Label
                  </label>
                  <Input
                    id="prod-pack-label"
                    value={packLabel}
                    onChange={(e) => setPackLabel(e.target.value)}
                    placeholder="10kg"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="prod-pack-val" className="mb-1 block text-xs font-medium text-slate-600">
                    Pack Value
                  </label>
                  <Input
                    id="prod-pack-val"
                    type="number"
                    step="0.001"
                    value={packValue}
                    onChange={(e) => setPackValue(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label htmlFor="prod-pack-unit" className="mb-1 block text-xs font-medium text-slate-600">
                    Pack Unit
                  </label>
                  <Input
                    id="prod-pack-unit"
                    value={packUnit}
                    onChange={(e) => setPackUnit(e.target.value)}
                    placeholder="kg / g / l / ml / pack"
                    required
                  />
                </div>
              </div>

              {modalProduct !== "new" && (
                <label className="inline-flex items-center gap-2 pt-1 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={isActive}
                    onChange={(e) => setIsActive(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 accent-[#14532D]"
                  />
                  Product active for review &amp; comparisons
                </label>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <Button variant="outline" onClick={() => setModalProduct(null)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  className="bg-[#14532D] hover:bg-[#166534]"
                  disabled={saveMutation.isPending}
                >
                  Save Product
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Map Raw Invoice Descriptions Modal */}
      {mapModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="map-raw-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <div className="mb-3 flex items-center justify-between">
              <h2 id="map-raw-title" className="text-base font-semibold text-slate-900">
                Map Raw Invoice Descriptions to SKU
              </h2>
              <button
                type="button"
                aria-label="Close mapping modal"
                onClick={() => setMapModalOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3">
              <div>
                <label htmlFor="map-target-sku" className="mb-1 block text-xs font-medium text-slate-600">
                  Target Canonical Product
                </label>
                <select
                  id="map-target-sku"
                  value={targetProductId}
                  onChange={(e) => setTargetProductId(e.target.value)}
                  className="h-9 w-full rounded-md border border-input bg-white px-2.5 text-xs text-slate-900"
                >
                  <option value="">Select canonical SKU...</option>
                  {items.map((p) => (
                    <option key={p.id} value={String(p.id)}>
                      {p.name} ({p.pack_size_label}) [{p.sku_code}]
                    </option>
                  ))}
                </select>
              </div>

              <div className="max-h-56 overflow-y-auto rounded-md border border-slate-200 divide-y divide-slate-100">
                {(unmappedQuery.data ?? []).length === 0 ? (
                  <p className="p-4 text-center text-xs text-slate-500">
                    No unmapped pending invoice descriptions right now.
                  </p>
                ) : (
                  (unmappedQuery.data ?? []).map((ln) => {
                    const checked = selectedLineIds.includes(ln.line_id);
                    return (
                      <label
                        key={ln.line_id}
                        className="flex cursor-pointer items-center gap-3 px-3 py-2 text-xs hover:bg-slate-50"
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setSelectedLineIds((prev) =>
                              e.target.checked
                                ? [...prev, ln.line_id]
                                : prev.filter((id) => id !== ln.line_id),
                            )
                          }
                          className="h-4 w-4 rounded border-slate-300 accent-[#14532D]"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="truncate font-mono font-medium text-slate-800">
                            {ln.raw_product_name}
                          </div>
                          <div className="text-[11px] text-slate-500">
                            {ln.invoice_uid} {ln.raw_pack_size ? `· ${ln.raw_pack_size}` : ""}
                          </div>
                        </div>
                      </label>
                    );
                  })
                )}
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button variant="outline" onClick={() => setMapModalOpen(false)}>
                  Cancel
                </Button>
                <Button
                  className="bg-[#14532D] hover:bg-[#166534]"
                  disabled={!targetProductId || selectedLineIds.length === 0 || mapMutation.isPending}
                  onClick={() => mapMutation.mutate()}
                >
                  Map Selected ({selectedLineIds.length})
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
