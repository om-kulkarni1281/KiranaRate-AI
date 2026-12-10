import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Download, Printer, Search } from "lucide-react";
import { catalogApi, ledgerApi } from "@/lib/api";
import { useIsMobile } from "@/lib/useIsMobile";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";

const PAGE_SIZE = 25;

export function PurchaseLedgerPage() {
  const isMobile = useIsMobile();
  const [search, setSearch] = useState("");
  const [productId, setProductId] = useState<string>("ALL");
  const [supplierId, setSupplierId] = useState<string>("ALL");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [comparableOnly, setComparableOnly] = useState(false);
  const [sortBy, setSortBy] = useState("purchase_date");
  const [sortDir, setSortDir] = useState("desc");
  const [page, setPage] = useState(0);

  const productsQuery = useQuery({
    queryKey: ["products"],
    queryFn: () => catalogApi.listProducts(),
  });
  const suppliersQuery = useQuery({
    queryKey: ["suppliers"],
    queryFn: catalogApi.listSuppliers,
  });

  const filterParams = {
    productId: productId === "ALL" ? undefined : Number(productId),
    supplierId: supplierId === "ALL" ? undefined : Number(supplierId),
    search,
    dateFrom: dateFrom || undefined,
    dateTo: dateTo || undefined,
    comparableOnly,
  };

  const ledgerQuery = useQuery({
    queryKey: ["purchases-ledger", filterParams, sortBy, sortDir, page],
    queryFn: () =>
      ledgerApi.listPurchases({
        ...filterParams,
        sortBy,
        sortDir,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });

  const items = ledgerQuery.data?.items ?? [];
  const total = ledgerQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const itcQuery = useQuery({
    queryKey: ["ledger-itc-summary"],
    queryFn: () => ledgerApi.getItcSummary(),
  });
  const itc = itcQuery.data;

  return (
    <div>
      <PageHeader
        title="Purchase Ledger"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={ledgerApi.exportTallyXmlUrl(filterParams)}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5 text-[#14532D]" />
              Tally XML
            </a>
            <button
              type="button"
              onClick={() => window.print()}
              className="print:hidden inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Printer className="h-3.5 w-3.5 text-slate-500" />
              Print
            </button>
            <a
              href={ledgerApi.exportGstCsvUrl(filterParams)}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5 text-[#14532D]" />
              GST Register (CSV)
            </a>
            <a
              href={ledgerApi.exportCsvUrl(filterParams)}
              className="inline-flex h-9 items-center gap-1.5 rounded-md bg-[#14532D] px-3.5 text-xs font-medium text-white hover:bg-[#166534]"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </a>
          </div>
        }
      />

      <Card>
        {itc && itc.invoice_count > 0 && (
          <div className="grid grid-cols-2 gap-3 border-b border-slate-200 bg-slate-50/70 px-5 py-3 text-xs sm:grid-cols-5">
            <div>
              <div className="text-[11px] text-slate-500">ITC Month ({itc.month_ym})</div>
              <div className="font-mono font-semibold text-slate-900">{itc.invoice_count} posted</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Taxable Value</div>
              <div className="font-mono font-semibold text-slate-900">{formatInrFromPaise(itc.taxable_paise)}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">CGST / SGST</div>
              <div className="font-mono font-semibold text-slate-900">
                {formatInrFromPaise(itc.cgst_paise)} / {formatInrFromPaise(itc.sgst_paise)}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">IGST</div>
              <div className="font-mono font-semibold text-slate-900">{formatInrFromPaise(itc.igst_paise)}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Total Input GST</div>
              <div className="font-mono font-semibold text-[#14532D]">{formatInrFromPaise(itc.total_tax_paise)}</div>
            </div>
          </div>
        )}
        {/* Filter & Sort Controls */}
        <div className="print:hidden space-y-3 border-b border-slate-200 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative w-full sm:w-60">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={search}
                onChange={(e) => {
                  setPage(0);
                  setSearch(e.target.value);
                }}
                placeholder="Search SKU, supplier, invoice #..."
                className="h-9 pl-8 text-xs"
              />
            </div>

            <select
              aria-label="Filter by product"
              value={productId}
              onChange={(e) => {
                setPage(0);
                setProductId(e.target.value);
              }}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-700"
            >
              <option value="ALL">All Products</option>
              {(productsQuery.data ?? []).map((p) => (
                <option key={p.id} value={String(p.id)}>
                  {p.name} ({p.pack_size_label})
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by supplier"
              value={supplierId}
              onChange={(e) => {
                setPage(0);
                setSupplierId(e.target.value);
              }}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-700"
            >
              <option value="ALL">All Suppliers</option>
              {(suppliersQuery.data ?? []).map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.name}
                </option>
              ))}
            </select>

            <Input
              type="date"
              aria-label="Date from"
              value={dateFrom}
              onChange={(e) => {
                setPage(0);
                setDateFrom(e.target.value);
              }}
              className="h-9 w-36 font-mono text-xs"
            />
            <Input
              type="date"
              aria-label="Date to"
              value={dateTo}
              onChange={(e) => {
                setPage(0);
                setDateTo(e.target.value);
              }}
              className="h-9 w-36 font-mono text-xs"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
            <label className="inline-flex items-center gap-2 text-slate-600">
              <input
                type="checkbox"
                checked={comparableOnly}
                onChange={(e) => {
                  setPage(0);
                  setComparableOnly(e.target.checked);
                }}
                className="h-4 w-4 rounded border-slate-300 accent-[#14532D]"
              />
              Comparable units only
            </label>

            <div className="flex items-center gap-2">
              <span className="text-slate-500">Sort by:</span>
              <select
                aria-label="Sort ledger"
                value={`${sortBy}:${sortDir}`}
                onChange={(e) => {
                  const [col, dir] = e.target.value.split(":");
                  setSortBy(col);
                  setSortDir(dir);
                  setPage(0);
                }}
                className="h-8 rounded-md border border-input bg-white px-2 text-xs text-slate-700"
              >
                <option value="purchase_date:desc">Newest Date</option>
                <option value="purchase_date:asc">Oldest Date</option>
                <option value="net_amount_paise:desc">Highest Amount</option>
                <option value="normalized_unit_price_paise:desc">Highest Unit Rate</option>
                <option value="normalized_unit_price_paise:asc">Lowest Unit Rate</option>
              </select>
            </div>
          </div>
        </div>

        {isMobile ? (
          <div className="divide-y divide-slate-100">
            {items.map((p) => (
              <div key={p.id} className="p-4 space-y-1.5 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-900">{p.product_name}</div>
                    <div className="text-[11px] text-slate-500">
                      {p.supplier_name} · {formatShortDate(p.purchase_date)}
                    </div>
                  </div>
                  <div className="text-right font-mono font-semibold text-slate-900">
                    {formatInrFromPaise(p.net_amount_paise)}
                  </div>
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <span>
                    {p.quantity} {p.unit} · Rate: {formatInrFromPaise(p.normalized_unit_price_paise)}
                  </span>
                  <Link
                    to={`/invoices/${p.invoice_id}`}
                    className="font-mono font-medium text-[#14532D] hover:underline"
                  >
                    {p.invoice_number ?? p.invoice_uid}
                  </Link>
                </div>
              </div>
            ))}
            {!ledgerQuery.isLoading && items.length === 0 && (
              <EmptyState
                icon={BookOpen}
                title="No purchase ledger records found"
                description="Approve verified invoices in the Invoices workbench to post entries into the ledger."
              />
            )}
          </div>
        ) : (
        <DataTableContainer>
          <thead>
            <DataTableHeaderRow>
              <th className="px-5 py-3">Date &amp; Invoice</th>
              <th className="px-4 py-3">Product &amp; Pack</th>
              <th className="px-4 py-3">Supplier</th>
              <th className="px-4 py-3 text-right">Billed Qty</th>
              <th className="px-4 py-3 text-right">Normalized Qty</th>
              <th className="px-4 py-3 text-right">Net Amount</th>
              <th className="px-4 py-3 text-right">Unit Rate</th>
              <th className="px-5 py-3">Comparison Status</th>
            </DataTableHeaderRow>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((p) => (
              <tr key={p.id} className="hover:bg-slate-50/70">
                <td className="px-5 py-3.5">
                  <div className="text-xs font-medium text-slate-900">
                    {formatShortDate(p.purchase_date)}
                  </div>
                  <Link
                    to={`/invoices/${p.invoice_id}`}
                    className="font-mono text-[11px] text-[#14532D] hover:underline"
                  >
                    {p.invoice_number ?? p.invoice_uid}
                  </Link>
                </td>
                <td className="px-4 py-3.5">
                  <div className="font-medium text-slate-900">{p.product_name}</div>
                  <div className="font-mono text-[11px] text-slate-500">
                    {p.product_sku} · {p.pack_size_label}
                  </div>
                </td>
                <td className="px-4 py-3.5 font-medium text-slate-800">{p.supplier_name}</td>
                <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-600">
                  {p.quantity} {p.unit}
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-700">
                  {p.normalized_quantity} × {p.canonical_unit_key}
                </td>
                <td className="px-4 py-3.5 text-right font-mono text-xs font-medium text-slate-900">
                  {formatInrFromPaise(p.net_amount_paise)}
                </td>
                <td className="px-4 py-3.5 text-right">
                  <div className="font-mono text-xs font-semibold text-[#14532D]">
                    {formatInrFromPaise(p.normalized_unit_price_paise)}
                  </div>
                  {p.standard_base_rate_paise !== null && p.standard_base_unit_label && (
                    <div className="font-mono text-[10px] text-slate-500">
                      ({formatInrFromPaise(p.standard_base_rate_paise)}/{p.standard_base_unit_label})
                    </div>
                  )}
                </td>
                <td className="px-5 py-3.5">
                  {p.is_comparable ? (
                    <StatusBadge tone="success">Comparable</StatusBadge>
                  ) : (
                    <span title={p.exclusion_reason ?? ""}>
                      <StatusBadge tone="warning">Excluded</StatusBadge>
                    </span>
                  )}
                </td>
              </tr>
            ))}
            {!ledgerQuery.isLoading && items.length === 0 && (
              <tr>
                <td colSpan={8}>
                  <EmptyState
                    icon={BookOpen}
                    title="No purchase ledger records found"
                    description="Approve verified invoices in the Invoices workbench to post entries into the ledger."
                  />
                </td>
              </tr>
            )}
          </tbody>
        </DataTableContainer>
        )}

        {/* Summary & Pagination Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-5 py-3 text-xs text-slate-600">
          <div>
            <strong>{total}</strong> record(s) matching filters · Verified Total:{" "}
            <strong className="font-mono text-slate-900">
              {formatInrFromPaise(ledgerQuery.data?.total_net_amount_paise ?? 0)}
            </strong>
          </div>
          <div className="flex items-center gap-2">
            <span>
              Page {page + 1} of {totalPages}
            </span>
            <Button
              variant="outline"
              className="h-7 px-2.5 text-xs"
              disabled={page <= 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              className="h-7 px-2.5 text-xs"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
