import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Camera,
  FileText,
  Globe,
  MessageSquare,
  RotateCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useIsMobile } from "@/lib/useIsMobile";
import { checkImageQuality } from "@/lib/imageQuality";
import { ApiError, catalogApi, invoicesApi } from "@/lib/api";
import { enqueueOfflineUpload, flushOfflineUploads, listOfflineUploads } from "@/lib/offlineQueue";
import { formatInrFromPaise, formatShortDate } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { DataTableContainer, DataTableHeaderRow, EmptyState } from "@/components/ui/data-table";
import { TableSkeletonRows } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/ui/page-header";
import { useToast } from "@/components/ui/toast";
import { InvoiceStatusBadge } from "@/components/invoices/InvoiceStatusBadge";

type FilterTab = "ALL" | "PENDING_REVIEW" | "PROCESSING" | "POSTED" | "SCAN_FAILED" | "REJECTED";

const FILTER_TABS: { key: FilterTab; label: string }[] = [
  { key: "ALL", label: "All" },
  { key: "PENDING_REVIEW", label: "Needs Review" },
  { key: "PROCESSING", label: "Queued / Scanning" },
  { key: "POSTED", label: "Posted" },
  { key: "SCAN_FAILED", label: "Failed" },
  { key: "REJECTED", label: "Rejected" },
];

export function InvoicesPage() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<FilterTab>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [supplierFilter, setSupplierFilter] = useState<string>("ALL");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const toast = useToast();
  const isMobile = useIsMobile();
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [offlineQueuedCount, setOfflineQueuedCount] = useState(0);
  const [isSyncingQueue, setIsSyncingQueue] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [qualityWarning, setQualityWarning] = useState<string | null>(null);

  async function refreshOfflineQueueCount() {
    const queued = await listOfflineUploads();
    setOfflineQueuedCount(queued.length);
  }

  async function syncOfflineQueue() {
    if (isSyncingQueue) return;
    setIsSyncingQueue(true);
    try {
      const res = await flushOfflineUploads((f) => invoicesApi.upload(f));
      await refreshOfflineQueueCount();
      if (res.synced > 0) {
        toast.success(`Synced ${res.synced} offline bill(s) to AI scanner.`, {
          dedupeKey: "offline-sync",
        });
        void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      }
    } finally {
      setIsSyncingQueue(false);
    }
  }

  useEffect(() => {
    void refreshOfflineQueueCount();
    const handleOnline = () => {
      void syncOfflineQueue();
    };
    window.addEventListener("online", handleOnline);
    return () => window.removeEventListener("online", handleOnline);
  }, []);

  const suppliersQuery = useQuery({
    queryKey: ["suppliers"],
    queryFn: catalogApi.listSuppliers,
  });

  const invoicesQuery = useQuery({
    queryKey: ["invoices", activeTab, searchQuery, supplierFilter],
    queryFn: () =>
      invoicesApi.list({
        status: activeTab,
        supplier_id: supplierFilter === "ALL" ? undefined : Number(supplierFilter),
        search: searchQuery,
      }),
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const hasProcessing = items.some(
        (i) => i.status === "QUEUED" || i.status === "SCANNING",
      );
      return hasProcessing ? 2000 : false;
    },
  });

  const uploadMutation = useMutation({
    mutationFn: async (files: File[]) => {
      const uploaded: string[] = [];
      const queuedOffline: string[] = [];
      const errors: string[] = [];
      for (const file of files) {
        if (typeof navigator !== "undefined" && !navigator.onLine) {
          await enqueueOfflineUpload(file);
          queuedOffline.push(file.name);
          continue;
        }
        try {
          const created = await invoicesApi.upload(file);
          uploaded.push(created.invoice_uid);
        } catch (err) {
          if (!(err instanceof ApiError)) {
            await enqueueOfflineUpload(file);
            queuedOffline.push(file.name);
          } else {
            errors.push(`${file.name}: ${err.message}`);
          }
        }
      }
      if (uploaded.length === 0 && queuedOffline.length === 0 && errors.length > 0) {
        throw new Error(errors[0]);
      }
      return { uploaded, queuedOffline, errors };
    },
    onSuccess: ({ uploaded, queuedOffline, errors }) => {
      setSelectedFiles([]);
      setUploadError(errors.length > 0 ? errors.join(" · ") : null);
      if (errors.length === 0) {
        setUploadOpen(false);
      }
      if (queuedOffline.length > 0) {
        void refreshOfflineQueueCount();
      }
      if (uploaded.length > 0 && queuedOffline.length > 0) {
        toast.warning(
          `Uploaded ${uploaded.length} bill(s) and queued ${queuedOffline.length} offline for auto-sync.`,
          { dedupeKey: "upload-result" },
        );
      } else if (queuedOffline.length > 0) {
        toast.warning(
          `Offline mode: queued ${queuedOffline.length} bill(s) locally. Will auto-upload when online.`,
          { dedupeKey: "upload-result" },
        );
      } else {
        toast.success(
          uploaded.length === 1
            ? `Uploaded ${uploaded[0]}. Background AI extraction queued.`
            : `Uploaded ${uploaded.length} bills (${uploaded.join(", ")}). Background AI extraction queued.`,
          { dedupeKey: "upload-result" },
        );
      }
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Failed to upload invoice.");
    },
  });

  const rescanMutation = useMutation({
    mutationFn: (invoiceId: number) => invoicesApi.rescan(invoiceId),
    onSuccess: (updated) => {
      toast.info(`Re-queued ${updated.invoice_uid} for Gemini AI scan.`, {
        dedupeKey: `rescan-${updated.id}`,
      });
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
  });

  const counts = useMemo(() => {
    const sc = invoicesQuery.data?.status_counts ?? {};
    return {
      ALL: sc.ALL ?? 0,
      PENDING_REVIEW: sc.PENDING_REVIEW ?? 0,
      PROCESSING: (sc.QUEUED ?? 0) + (sc.SCANNING ?? 0),
      POSTED: (sc.POSTED ?? 0) + (sc.APPROVED ?? 0),
      SCAN_FAILED: sc.SCAN_FAILED ?? 0,
      REJECTED: sc.REJECTED ?? 0,
    };
  }, [invoicesQuery.data]);

  function handleFilesChange(fileList: FileList | null, append = false) {
    setUploadError(null);
    setQualityWarning(null);
    if (!fileList || fileList.length === 0) {
      if (!append) setSelectedFiles([]);
      return;
    }
    const valid: File[] = [];
    for (const file of Array.from(fileList)) {
      if (!["image/jpeg", "image/png", "image/webp", "application/pdf"].includes(file.type)) {
        setUploadError("Only JPEG, PNG, WEBP, and PDF invoices are supported.");
        if (!append) setSelectedFiles([]);
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        setUploadError(`${file.name} exceeds the 5 MB upload limit.`);
        if (!append) setSelectedFiles([]);
        return;
      }
      valid.push(file);
    }
    setSelectedFiles((prev) => (append ? [...prev, ...valid] : valid));
    if (valid[0]) {
      void checkImageQuality(valid[0]).then((msg) => {
        if (msg) setQualityWarning(msg);
      });
    }
  }

  function submitUpload(e: React.FormEvent) {
    e.preventDefault();
    if (selectedFiles.length === 0) {
      setUploadError("Select a JPEG, PNG, WEBP, or PDF invoice first.");
      return;
    }
    uploadMutation.mutate(selectedFiles);
  }

  const items = invoicesQuery.data?.items ?? [];

  const markPaidMutation = useMutation({
    mutationFn: (row: { id: number; total_paise: number | null }) =>
      invoicesApi.recordPayment(row.id, { paid_paise: row.total_paise ?? 0 }),
    onSuccess: (updated) => {
      toast.success(`Marked ${updated.invoice_number ?? updated.invoice_uid} as PAID.`);
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      void queryClient.invalidateQueries({ queryKey: ["suppliers-manage"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to update payment status.");
    },
  });

  return (
    <div>
      <PageHeader
        title="Invoices"
        actions={
          <Button
            className="h-9 bg-[#14532D] px-3.5 text-xs hover:bg-[#166534]"
            onClick={() => {
              setUploadError(null);
              setSelectedFiles([]);
              setUploadOpen(true);
            }}
          >
            <Upload className="h-3.5 w-3.5" />
            Upload Invoice
          </Button>
        }
      />

      {offlineQueuedCount > 0 && (
        <div
          role="status"
          className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900"
        >
          <span>
            <strong>{offlineQueuedCount}</strong> bill(s) queued offline and waiting to upload.
          </span>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-7 border-amber-300 bg-white text-xs text-amber-900 hover:bg-amber-100"
            disabled={isSyncingQueue}
            onClick={() => void syncOfflineQueue()}
          >
            {isSyncingQueue ? "Syncing..." : "Sync Now"}
          </Button>
        </div>
      )}

      <Card>
        {/* Filter Tabs + Search Row */}
        <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-1.5">
            {FILTER_TABS.map((tab) => {
              const active = activeTab === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setActiveTab(tab.key)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    active
                      ? "bg-[#F0FDF4] text-[#14532D]"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                  )}
                >
                  <span>{tab.label}</span>
                  <span
                    className={cn(
                      "rounded-full px-1.5 py-0.5 font-mono text-[10px]",
                      active ? "bg-[#DCFCE7] text-[#14532D]" : "bg-slate-100 text-slate-500",
                    )}
                  >
                    {counts[tab.key]}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search invoice # or supplier..."
                className="h-9 pl-8 text-xs"
              />
            </div>

            <select
              aria-label="Filter by supplier"
              value={supplierFilter}
              onChange={(e) => setSupplierFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="ALL">All Suppliers</option>
              {(suppliersQuery.data ?? []).map((sup) => (
                <option key={sup.id} value={String(sup.id)}>
                  {sup.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {isMobile ? (
          <div className="divide-y divide-slate-100">
            {invoicesQuery.isLoading && (
              <div className="p-4 space-y-3">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="h-24 animate-pulse rounded-lg bg-slate-100" />
                ))}
              </div>
            )}
            {invoicesQuery.isError && (
              <div className="px-4 py-8 text-center text-sm text-rose-700">
                Failed to load invoices. Please refresh or sign in again.
              </div>
            )}
            {!invoicesQuery.isLoading &&
              !invoicesQuery.isError &&
              items.map((row) => (
                <div key={row.id} className="p-4 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-slate-900">
                        {row.supplier_name ?? row.extracted_supplier_name ?? "Unassigned Supplier"}
                      </div>
                      <div className="font-mono text-[11px] text-slate-500">
                        {row.invoice_number ?? row.invoice_uid} · {formatShortDate(row.invoice_date)}
                      </div>
                    </div>
                    <div className="text-right shrink-0 font-mono text-sm font-semibold text-slate-900">
                      {row.total_paise !== null ? formatInrFromPaise(row.total_paise) : "—"}
                    </div>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <InvoiceStatusBadge status={row.status} />
                    <Link
                      to={`/invoices/${row.id}`}
                      className={cn(
                        "inline-flex h-8 items-center rounded-md px-3 text-xs font-medium",
                        row.status === "PENDING_REVIEW"
                          ? "bg-[#14532D] text-white"
                          : "border border-slate-200 bg-white text-slate-700",
                      )}
                    >
                      {row.status === "PENDING_REVIEW" ? "Review" : "View"}
                    </Link>
                  </div>
                </div>
              ))}
            {!invoicesQuery.isLoading && !invoicesQuery.isError && items.length === 0 && (
              <EmptyState
                icon={FileText}
                title="No invoices found"
                description="Upload a distributor invoice image to start automated Gemini extraction and human verification."
                action={
                  <Button
                    className="h-8 bg-[#14532D] px-3 text-xs hover:bg-[#166534]"
                    onClick={() => setUploadOpen(true)}
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Upload First Invoice
                  </Button>
                }
              />
            )}
          </div>
        ) : (
          <DataTableContainer>
            <thead>
              <DataTableHeaderRow>
                <th className="px-5 py-3">Invoice Ref</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Invoice Date</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3 text-right">Line Items</th>
                <th className="px-4 py-3 text-right">Total (INR)</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-5 py-3 text-right">Action</th>
              </DataTableHeaderRow>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {invoicesQuery.isLoading && <TableSkeletonRows cols={8} rows={5} />}
              {invoicesQuery.isError && (
                <tr>
                  <td colSpan={8} className="px-5 py-10 text-center text-sm text-rose-700">
                    Failed to load invoices. Please refresh or sign in again.
                  </td>
                </tr>
              )}
              {!invoicesQuery.isLoading &&
                !invoicesQuery.isError &&
                items.map((row) => (
                  <tr key={row.id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-5 py-3.5">
                      <div className="font-mono text-[12px] font-medium text-slate-900">
                        {row.invoice_number ?? "Pending Extraction"}
                      </div>
                      <div className="font-mono text-[11px] text-slate-400">{row.invoice_uid}</div>
                    </td>
                    <td className="px-4 py-3.5 font-medium text-slate-900">
                      {row.supplier_name ?? row.extracted_supplier_name ?? "—"}
                    </td>
                    <td className="px-4 py-3.5 text-[12px] text-slate-600">
                      {formatShortDate(row.invoice_date)}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500">
                        {row.source === "WEB" ? (
                          <Globe className="h-3 w-3 text-slate-400" />
                        ) : (
                          <MessageSquare className="h-3 w-3 text-slate-400" />
                        )}
                        {row.source === "WEB" ? "Web Upload" : "Telegram"}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono text-[12px] tabular-nums text-slate-600">
                      {row.line_count > 0 ? `${row.line_count} rows` : "—"}
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono font-medium tabular-nums text-slate-900">
                      {row.total_paise !== null ? formatInrFromPaise(row.total_paise) : "—"}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-col gap-1">
                        <InvoiceStatusBadge status={row.status} />
                        {(row.status === "POSTED" || row.status === "APPROVED") && (
                          <span className="text-[11px] font-medium text-slate-500">
                            {row.payment_status === "PAID"
                              ? "Paid"
                              : row.payment_status === "PARTIAL"
                                ? `Partial (${formatInrFromPaise(row.paid_paise ?? 0)})`
                                : row.due_date
                                  ? `Unpaid · Due ${formatShortDate(row.due_date)}`
                                  : "Unpaid"}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        {(row.status === "POSTED" || row.status === "APPROVED") &&
                          row.payment_status !== "PAID" &&
                          row.total_paise !== null && (
                            <button
                              type="button"
                              disabled={markPaidMutation.isPending}
                              onClick={() => markPaidMutation.mutate(row)}
                              className="inline-flex h-7 items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 text-xs font-medium text-[#14532D] hover:bg-emerald-100"
                            >
                              Mark Paid
                            </button>
                          )}
                        {row.status === "SCAN_FAILED" && (
                          <button
                            type="button"
                            disabled={rescanMutation.isPending}
                            onClick={() => rescanMutation.mutate(row.id)}
                            className="inline-flex h-7 items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <RotateCw className="h-3 w-3" />
                            Retry
                          </button>
                        )}
                        <Link
                          to={`/invoices/${row.id}`}
                          className={cn(
                            "inline-flex h-7 items-center rounded-md px-2.5 text-xs font-medium",
                            row.status === "PENDING_REVIEW"
                              ? "bg-[#14532D] text-white hover:bg-[#166534]"
                              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
                          )}
                        >
                          {row.status === "PENDING_REVIEW" ? "Review" : "View"}
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              {!invoicesQuery.isLoading && !invoicesQuery.isError && items.length === 0 && (
                <tr>
                  <td colSpan={8}>
                    <EmptyState
                      icon={FileText}
                      title="No invoices found"
                      description="Upload a distributor invoice image to start automated Gemini extraction and human verification."
                      action={
                        <Button
                          className="h-8 bg-[#14532D] px-3 text-xs hover:bg-[#166534]"
                          onClick={() => setUploadOpen(true)}
                        >
                          <Upload className="h-3.5 w-3.5" />
                          Upload First Invoice
                        </Button>
                      }
                    />
                  </td>
                </tr>
              )}
            </tbody>
          </DataTableContainer>
        )}

        {isMobile && !uploadOpen && (
          <button
            type="button"
            onClick={() => {
              setUploadError(null);
              setSelectedFiles([]);
              setUploadOpen(true);
            }}
            className="fixed bottom-5 right-5 z-30 inline-flex items-center gap-2 rounded-full bg-[#14532D] px-4 py-3 text-xs font-semibold text-white shadow-lg hover:bg-[#166534]"
          >
            <Camera className="h-4 w-4" />
            Scan Bill
          </button>
        )}
      </Card>

      {/* Upload Invoice Modal */}
      {uploadOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="upload-dialog-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 id="upload-dialog-title" className="text-base font-semibold text-slate-900">
                Upload Wholesale Invoice
              </h2>
              <button
                type="button"
                aria-label="Close upload modal"
                onClick={() => setUploadOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {uploadError && (
              <div
                role="alert"
                className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
              >
                {uploadError}
              </div>
            )}
            {qualityWarning && !uploadError && (
              <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                {qualityWarning}
              </div>
            )}

            <form onSubmit={submitUpload} className="space-y-4">
              <label
                htmlFor="invoice-file-input"
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  handleFilesChange(e.dataTransfer.files, false);
                }}
                className={cn(
                  "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-8 text-center transition-colors",
                  isDragging
                    ? "border-[#14532D] bg-[#F0FDF4]"
                    : "border-slate-200 bg-slate-50/70 hover:border-[#14532D]/50 hover:bg-slate-50",
                )}
              >
                <Upload className="mb-2 h-6 w-6 text-slate-400" />
                <span className="text-sm font-medium text-slate-800">
                  {selectedFiles.length === 0
                    ? "Drag & drop or choose JPEG, PNG, WEBP, or PDF invoices"
                    : selectedFiles.length === 1
                      ? selectedFiles[0].name
                      : `${selectedFiles.length} bills selected (${selectedFiles.map((f) => f.name).join(", ")})`}
                </span>
                <span className="mt-1 text-xs text-slate-500">
                  Max 5 MB per file · Duplicates blocked via SHA-256 checksum
                </span>
                <input
                  id="invoice-file-input"
                  type="file"
                  multiple
                  accept="image/jpeg,image/png,image/webp,application/pdf"
                  className="sr-only"
                  onChange={(e) => handleFilesChange(e.target.files, false)}
                />
              </label>

              {selectedFiles.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {selectedFiles.map((file, idx) => (
                    <span
                      key={`${file.name}-${idx}`}
                      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700"
                    >
                      <FileText className="h-3 w-3 text-[#14532D]" />
                      <span className="max-w-[160px] truncate">{file.name}</span>
                      <button
                        type="button"
                        aria-label={`Remove ${file.name}`}
                        onClick={() =>
                          setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="text-slate-400 hover:text-rose-600"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor="invoice-camera-input"
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Camera className="h-3.5 w-3.5 text-[#14532D]" />
                  Capture Photo
                  <input
                    id="invoice-camera-input"
                    type="file"
                    accept="image/*"
                    capture="environment"
                    className="sr-only"
                    onChange={(e) => handleFilesChange(e.target.files, true)}
                  />
                </label>

                <div className="flex items-center gap-2">
                  <Button variant="outline" onClick={() => setUploadOpen(false)}>
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    className="bg-[#14532D] hover:bg-[#166534]"
                    disabled={uploadMutation.isPending}
                  >
                    {uploadMutation.isPending
                      ? "Uploading..."
                      : selectedFiles.length > 1
                        ? `Upload ${selectedFiles.length} & Scan`
                        : "Upload & Scan"}
                  </Button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
