import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Contrast,
  Plus,
  RotateCcw,
  RotateCw,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { cn } from "@/lib/utils";
import { catalogApi, invoicesApi } from "@/lib/api";
import { formatInrFromPaise, inputToPaise, paiseToInput } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { useToast } from "@/components/ui/toast";
import { InvoiceStatusBadge } from "@/components/invoices/InvoiceStatusBadge";
import type { InvoiceDetail, ProposedSku, ReviewUpdatePayload, SkuMatchStatus } from "@/types/invoices";

interface EditableLine {
  id: number | null;
  lineNumber: number;
  rawProductName: string;
  rawPackSize: string | null;
  hasUncertainDiscount: boolean;
  productId: number | null;
  confidence: number | null;
  quantity: string;
  unit: string;
  lineTotalInr: string;
  isVerified: boolean;
  historicalAvgRatePaise: number | null;
  rateHikePct: number | null;
  rateHikeFlag: boolean;
  matchStatus: SkuMatchStatus;
  proposedSku: ProposedSku | null;
}

export function InvoiceReviewPage() {
  const { user } = useAuth();
  const isStaff = (user?.role ?? "ADMIN").toUpperCase() === "STAFF";
  const { invoiceId } = useParams<{ invoiceId: string }>();
  const numericId = Number(invoiceId);
  const queryClient = useQueryClient();

  // Image Viewer State
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);
  const [highContrast, setHighContrast] = useState(false);

  // Form State hydrated from backend detail
  const [supplierId, setSupplierId] = useState<number | null>(null);
  const [supplierName, setSupplierName] = useState("");
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [taxInr, setTaxInr] = useState("");
  const [totalInr, setTotalInr] = useState("");
  const [lines, setLines] = useState<EditableLine[]>([]);

  // Feedback & Modals
  const toast = useToast();
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");

  const [skuModalLineIndex, setSkuModalLineIndex] = useState<number | null>(null);
  const [newSkuName, setNewSkuName] = useState("");
  const [newSkuBrand, setNewSkuBrand] = useState("");
  const [newSkuPackLabel, setNewSkuPackLabel] = useState("");
  const [newSkuPackVal, setNewSkuPackVal] = useState("1");
  const [newSkuPackUnit, setNewSkuPackUnit] = useState("kg");
  const [imageLoadFailed, setImageLoadFailed] = useState(false);
  const [showImageMobile, setShowImageMobile] = useState(true);

  const detailQuery = useQuery({
    queryKey: ["invoice", numericId],
    queryFn: () => invoicesApi.getDetail(numericId),
    enabled: Number.isFinite(numericId) && numericId > 0,
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st === "QUEUED" || st === "SCANNING" ? 2000 : false;
    },
  });

  const productsQuery = useQuery({
    queryKey: ["products"],
    queryFn: () => catalogApi.listProducts(),
  });

  const suppliersQuery = useQuery({
    queryKey: ["suppliers"],
    queryFn: catalogApi.listSuppliers,
  });

  function hydrateForm(data: InvoiceDetail) {
    setImageLoadFailed(false);
    setSupplierId(data.supplier_id);
    setSupplierName(data.supplier_name ?? data.extracted_supplier_name ?? "");
    setInvoiceNumber(data.invoice_number ?? "");
    setInvoiceDate(data.invoice_date ?? "");
    setTaxInr(paiseToInput(data.tax_paise));
    setTotalInr(paiseToInput(data.total_paise));
    setLines(
      data.lines.map((ln) => ({
        id: ln.id,
        lineNumber: ln.line_number,
        rawProductName: ln.raw_product_name,
        rawPackSize: ln.raw_pack_size,
        hasUncertainDiscount: ln.raw_discount_paise === null,
        productId: ln.product_id,
        confidence: ln.suggested_match_confidence,
        quantity: ln.verified_quantity ?? ln.raw_quantity ?? "",
        unit: ln.verified_unit ?? ln.raw_unit ?? "",
        lineTotalInr: paiseToInput(ln.verified_line_total_paise ?? ln.raw_line_total_paise),
        isVerified: ln.is_verified,
        historicalAvgRatePaise: ln.historical_avg_rate_paise ?? null,
        rateHikePct: ln.rate_hike_pct ?? null,
        rateHikeFlag: Boolean(ln.rate_hike_flag),
        matchStatus:
          ln.match_status ??
          (ln.product_id !== null
            ? "EXISTING_MATCH"
            : ln.proposed_sku
              ? "NEW_SKU_SUGGESTED"
              : "NEEDS_CLARIFICATION"),
        proposedSku: ln.proposed_sku ?? null,
      })),
    );
  }

  useEffect(() => {
    if (detailQuery.data) {
      hydrateForm(detailQuery.data);
    }
  }, [detailQuery.data]);

  function buildPayload(includeCreateSku = false): ReviewUpdatePayload {
    return {
      supplier_id: supplierId,
      supplier_name: supplierName.trim() || null,
      invoice_number: invoiceNumber.trim() || null,
      invoice_date: invoiceDate.trim() || null,
      tax_paise: inputToPaise(taxInr),
      total_paise: inputToPaise(totalInr),
      lines: lines.map((ln, idx) => ({
        id: ln.id,
        line_number: idx + 1,
        raw_product_name: ln.rawProductName,
        product_id: ln.productId,
        verified_quantity: ln.quantity.trim() || null,
        verified_unit: ln.unit.trim() || null,
        verified_line_total_paise: inputToPaise(ln.lineTotalInr),
        is_verified: ln.isVerified,
        ...(includeCreateSku && ln.productId === null && ln.proposedSku && ln.isVerified
          ? { create_sku: ln.proposedSku }
          : {}),
      })),
    };
  }

  const saveDraftMutation = useMutation({
    mutationFn: () => invoicesApi.saveDraft(numericId, buildPayload(false)),
    onSuccess: (updated) => {
      toast.dismissByKey("save-draft-err");
      toast.success("Draft changes saved.", { dedupeKey: "save-draft-ok" });
      queryClient.setQueryData(["invoice", numericId], updated);
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to save draft.", {
        title: "Could not save draft",
        dedupeKey: "save-draft-err",
      });
    },
  });

  const approveMutation = useMutation({
    mutationFn: () => invoicesApi.approve(numericId, buildPayload(true)),
    onSuccess: (posted) => {
      toast.dismissByKey("approve-err");
      toast.success("Invoice approved and posted atomically to Purchase Ledger.", {
        dedupeKey: "approve-ok",
      });
      queryClient.setQueryData(["invoice", numericId], posted);
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      void queryClient.invalidateQueries({ queryKey: ["products"] });
      void queryClient.invalidateQueries({ queryKey: ["suppliers"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Approval failed.", {
        title: "Approval blocked",
        persistent: true,
        dedupeKey: "approve-err",
      });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: () => invoicesApi.reject(numericId, rejectReason),
    onSuccess: () => {
      setRejectOpen(false);
      toast.dismissByKey("reject-err");
      toast.success("Invoice marked as REJECTED.", { dedupeKey: "reject-ok" });
      void queryClient.invalidateQueries({ queryKey: ["invoice", numericId] });
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Rejection failed.", {
        title: "Rejection failed",
        persistent: true,
        dedupeKey: "reject-err",
      });
    },
  });

  const rescanMut = useMutation({
    mutationFn: () => invoicesApi.rescan(numericId),
    onSuccess: () => {
      toast.info("AI scan re-queued. Refreshing extraction status...", {
        dedupeKey: "rescan-ok",
      });
      void queryClient.invalidateQueries({ queryKey: ["invoice", numericId] });
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Could not retry AI scan.", {
        dedupeKey: "rescan-err",
      });
    },
  });

  const createSkuMutation = useMutation({
    mutationFn: () =>
      catalogApi.createProduct({
        name: newSkuName,
        brand: newSkuBrand || undefined,
        pack_size_label: newSkuPackLabel,
        pack_value: newSkuPackVal,
        pack_unit: newSkuPackUnit,
      }),
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["products"] });
      if (skuModalLineIndex !== null) {
        setLines((prev) =>
          prev.map((ln, idx) =>
            idx === skuModalLineIndex
              ? { ...ln, productId: created.id, confidence: 100 }
              : ln,
          ),
        );
      }
      setSkuModalLineIndex(null);
      setNewSkuName("");
      setNewSkuBrand("");
      setNewSkuPackLabel("");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Failed to create SKU.", {
        dedupeKey: "create-sku-err",
      });
    },
  });

  const invoice = detailQuery.data;
  const isEditable = invoice?.status === "PENDING_REVIEW";

  useEffect(() => {
    if (!isEditable) return;
    function onKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !approveMutation.isPending) {
        e.preventDefault();
        approveMutation.mutate();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isEditable, approveMutation]);

  const linesSumPaise = useMemo(
    () => lines.reduce((sum, ln) => sum + (inputToPaise(ln.lineTotalInr) ?? 0), 0),
    [lines],
  );
  const taxPaise = inputToPaise(taxInr) ?? 0;
  const targetTotalPaise = inputToPaise(totalInr);
  const diffPaise = targetTotalPaise !== null ? targetTotalPaise - linesSumPaise : null;
  const isBalanced =
    targetTotalPaise !== null &&
    (linesSumPaise === targetTotalPaise ||
      (taxPaise > 0 && linesSumPaise + taxPaise === targetTotalPaise));

  const verifiedCount = lines.filter(
    (l) => l.isVerified && (l.productId !== null || l.proposedSku !== null),
  ).length;
  const highConfidenceReadyCount = lines.filter(
    (l) =>
      !l.isVerified &&
      l.productId !== null &&
      l.confidence !== null &&
      l.confidence >= 85 &&
      l.quantity.trim() !== "" &&
      l.unit.trim() !== "" &&
      (inputToPaise(l.lineTotalInr) ?? 0) > 0,
  ).length;

  function verifyHighConfidenceLines() {
    setLines((prev) =>
      prev.map((ln) =>
        !ln.isVerified &&
        ln.productId !== null &&
        ln.confidence !== null &&
        ln.confidence >= 85 &&
        ln.quantity.trim() !== "" &&
        ln.unit.trim() !== "" &&
        (inputToPaise(ln.lineTotalInr) ?? 0) > 0
          ? { ...ln, isVerified: true }
          : ln,
      ),
    );
    toast.info("High-confidence rows marked verified. Confirm totals before approving.", {
      dedupeKey: "verify-hc",
    });
  }

  const matchedReadyCount = lines.filter(
    (l) =>
      !l.isVerified &&
      l.productId !== null &&
      l.quantity.trim() !== "" &&
      l.unit.trim() !== "" &&
      (inputToPaise(l.lineTotalInr) ?? 0) > 0,
  ).length;

  function verifyAllMatchedLines() {
    setLines((prev) =>
      prev.map((ln) =>
        !ln.isVerified &&
        ln.productId !== null &&
        ln.quantity.trim() !== "" &&
        ln.unit.trim() !== "" &&
        (inputToPaise(ln.lineTotalInr) ?? 0) > 0
          ? { ...ln, isVerified: true }
          : ln,
      ),
    );
    toast.info("All SKU-matched rows marked verified. Confirm totals before approving.", {
      dedupeKey: "verify-matched",
    });
  }

  function updateLine(index: number, patch: Partial<EditableLine>) {
    setLines((prev) => prev.map((ln, idx) => (idx === index ? { ...ln, ...patch } : ln)));
  }

  function reconcileLineTotals() {
    if (targetTotalPaise === null || linesSumPaise <= 0 || lines.length === 0) return;
    // If line totals already appear tax-inclusive (closer to targetTotalPaise than targetTotalPaise - taxPaise),
    // reconcile directly to targetTotalPaise instead of subtracting taxPaise twice.
    const exclTargetPaise = Math.max(0, targetTotalPaise - taxPaise);
    const useInclusiveTarget =
      taxPaise <= 0 ||
      Math.abs(linesSumPaise - targetTotalPaise) <= Math.abs(linesSumPaise - exclTargetPaise);
    const targetLinesPaise = useInclusiveTarget ? Math.max(0, targetTotalPaise) : exclTargetPaise;
    const ratio = targetLinesPaise / linesSumPaise;
    let allocated = 0;
    const nextLines = lines.map((ln, idx) => {
      const cur = inputToPaise(ln.lineTotalInr) ?? 0;
      const nextPaise =
        idx === lines.length - 1
          ? Math.max(0, targetLinesPaise - allocated)
          : Math.max(0, Math.round(cur * ratio));
      allocated += nextPaise;
      return { ...ln, lineTotalInr: (nextPaise / 100).toFixed(2) };
    });
    setLines(nextLines);
    toast.info("Line totals proportionally reconciled to match invoice grand total.", {
      dedupeKey: "reconcile",
    });
  }

  function addManualLine() {
    setLines((prev) => [
      ...prev,
      {
        id: null,
        lineNumber: prev.length + 1,
        rawProductName: "Manual Line Item",
        rawPackSize: null,
        hasUncertainDiscount: false,
        productId: null,
        confidence: null,
        quantity: "1",
        unit: "pack",
        lineTotalInr: "0.00",
        isVerified: false,
        historicalAvgRatePaise: null,
        rateHikePct: null,
        rateHikeFlag: false,
        matchStatus: "NEEDS_CLARIFICATION",
        proposedSku: null,
      },
    ]);
  }

  if (detailQuery.isLoading) {
    return <p className="py-12 text-center text-sm text-slate-500">Loading invoice review...</p>;
  }
  if (detailQuery.isError || !invoice) {
    return (
      <div className="py-12 text-center">
        <p className="text-sm text-rose-700">Invoice could not be loaded.</p>
        <Link to="/invoices" className="mt-2 inline-block text-xs font-medium text-[#14532D] underline">
          Return to Invoices
        </Link>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Invoice Verification"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/invoices"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              All Invoices
            </Link>
            {isEditable && (
              <>
                <Button
                  variant="outline"
                  className="h-9 px-3 text-xs"
                  disabled={saveDraftMutation.isPending}
                  onClick={() => saveDraftMutation.mutate()}
                >
                  Save Draft
                </Button>
                {isStaff ? (
                  <span className="rounded-md border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800">
                    Staff role: Owner/Admin approval required
                  </span>
                ) : (
                  <>
                    <Button
                      variant="outline"
                      className="h-9 border-rose-200 px-3 text-xs text-rose-700 hover:bg-rose-50"
                      onClick={() => {
                        toast.dismissByKey("reject-err");
                        setRejectOpen(true);
                      }}
                    >
                      <X className="h-3.5 w-3.5" />
                      Reject Invoice
                    </Button>
                    <Button
                      className="h-9 bg-[#14532D] px-3.5 text-xs hover:bg-[#166534]"
                      disabled={approveMutation.isPending}
                      onClick={() => approveMutation.mutate()}
                    >
                      <Check className="h-3.5 w-3.5" />
                      {approveMutation.isPending ? "Posting..." : "Approve & Post to Ledger"}
                    </Button>
                  </>
                )}
              </>
            )}
          </div>
        }
      />

      {/* Status Strip */}
      <div className="sticky top-16 z-20 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white/95 px-4 py-2.5 text-xs shadow-sm backdrop-blur-sm">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono font-medium text-slate-900">{invoice.invoice_uid}</span>
          <InvoiceStatusBadge status={invoice.status} />
          {invoice.error_message && (
            <span className="text-rose-700">{invoice.error_message}</span>
          )}
          {invoice.rejection_reason && (
            <span className="text-slate-600">Reason: {invoice.rejection_reason}</span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-slate-600">
            Verified rows:{" "}
            <strong className="font-mono text-slate-900">
              {verifiedCount}/{lines.length}
            </strong>
          </span>
          <span
            className={cn(
              "inline-flex items-center gap-1 font-mono font-medium",
              isBalanced ? "text-[#14532D]" : "text-amber-700",
            )}
          >
            {isBalanced ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <AlertCircle className="h-3.5 w-3.5" />
            )}
            {isBalanced
              ? "Total Balanced"
              : diffPaise !== null
                ? `Total Mismatch (${diffPaise >= 0 ? "+" : "-"}${formatInrFromPaise(Math.abs(diffPaise))})`
                : "Total Mismatch"}
          </span>
          {isEditable && !isBalanced && targetTotalPaise !== null && linesSumPaise > 0 && (
            <button
              type="button"
              onClick={reconcileLineTotals}
              className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 hover:bg-amber-100"
            >
              Reconcile Totals
            </button>
          )}
        </div>
      </div>

      {invoice.status === "SCAN_FAILED" && (
        <div
          role="alert"
          className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-900"
        >
          <div>
            <p className="font-semibold">AI bill scan could not complete</p>
            <p className="mt-0.5 text-rose-700">
              You can retry the AI scan or enter the line items manually below.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={rescanMut.isPending}
            onClick={() => rescanMut.mutate()}
            className="border-rose-300 bg-white text-rose-800 hover:bg-rose-100"
          >
            {rescanMut.isPending ? "Retrying Scan..." : "Retry AI Scan"}
          </Button>
        </div>
      )}

      {isEditable && invoice.duplicate_posted_invoice_uid && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-amber-700" />
          <span>
            Duplicate Bill Warning: Posted invoice{" "}
            <strong className="font-mono">{invoice.duplicate_posted_invoice_uid}</strong> already
            exists for this supplier, invoice number, and date.
          </span>
        </div>
      )}

      {/* Two-Panel Workspace */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* LEFT PANEL: Original Invoice Viewer */}
        <Card className="flex flex-col overflow-hidden xl:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-800">Original Invoice Image</span>
              <button
                type="button"
                onClick={() => setShowImageMobile((prev) => !prev)}
                className="rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-100 xl:hidden"
              >
                {showImageMobile ? "Hide" : "Show"}
              </button>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label="Zoom out"
                onClick={() => setZoom((z) => Math.max(60, z - 15))}
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <span className="w-11 text-center font-mono text-[11px] text-slate-600">{zoom}%</span>
              <button
                type="button"
                aria-label="Zoom in"
                onClick={() => setZoom((z) => Math.min(180, z + 15))}
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                aria-label="Rotate 90 degrees"
                onClick={() => setRotation((r) => (r + 90) % 360)}
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <RotateCw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                aria-label="Toggle high contrast"
                aria-pressed={highContrast}
                onClick={() => setHighContrast((c) => !c)}
                className={cn(
                  "rounded p-1.5 transition-colors",
                  highContrast
                    ? "bg-[#14532D] text-white"
                    : "text-slate-500 hover:bg-slate-100 hover:text-slate-900",
                )}
              >
                <Contrast className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                aria-label="Reset viewer"
                onClick={() => {
                  setZoom(100);
                  setRotation(0);
                  setHighContrast(false);
                }}
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div
            className={cn(
              "min-h-[520px] flex-1 items-start justify-center overflow-auto bg-slate-100/90 p-5",
              showImageMobile ? "flex" : "hidden xl:flex",
            )}
          >
            {invoice.mime_type === "application/pdf" ? (
              <iframe
                src={invoicesApi.imageUrl(invoice.id)}
                title={`Original invoice PDF ${invoice.invoice_uid}`}
                className="h-[620px] w-full rounded border border-slate-300 bg-white shadow-sm"
              />
            ) : imageLoadFailed ? (
              <div className="flex max-w-sm flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center shadow-xs">
                <AlertTriangle className="h-6 w-6 text-amber-600" />
                <p className="mt-2 text-xs font-semibold text-slate-800">
                  Original bill image unavailable
                </p>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
                  The file could not be loaded or was cleared from temporary server storage. You can still review and verify the extracted items on the right.
                </p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="mt-3"
                  onClick={() => setImageLoadFailed(false)}
                >
                  Retry Image
                </Button>
              </div>
            ) : (
              <img
                src={invoicesApi.imageUrl(invoice.id)}
                alt={`Original invoice ${invoice.invoice_uid}`}
                onError={() => setImageLoadFailed(true)}
                className="max-w-full origin-top rounded border border-slate-300 bg-white shadow-sm transition-transform duration-150"
                style={{
                  transform: `scale(${zoom / 100}) rotate(${rotation}deg)`,
                  filter: highContrast ? "contrast(165%) grayscale(100%)" : "none",
                }}
              />
            )}
          </div>
        </Card>

        {/* RIGHT PANEL: Editable Extracted Invoice Information */}
        <section className="flex flex-col gap-4 xl:col-span-7">
          <Card className="p-5">
            <div className="mb-3.5 flex items-center justify-between">
              <h2 className="text-[14px] font-semibold text-slate-900">
                Invoice Header &amp; Supplier Confirmation
              </h2>
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
                {invoice.currency}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="review-supplier-select"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Existing Supplier
                </label>
                <select
                  id="review-supplier-select"
                  disabled={!isEditable}
                  value={supplierId ?? ""}
                  onChange={(e) => {
                    const val = e.target.value ? Number(e.target.value) : null;
                    setSupplierId(val);
                    const matched = (suppliersQuery.data ?? []).find((s) => s.id === val);
                    if (matched) setSupplierName(matched.name);
                  }}
                  className="h-9 w-full rounded-md border border-input bg-white px-2.5 text-xs text-slate-900 disabled:opacity-60"
                >
                  <option value="">Create / confirm by name →</option>
                  {(suppliersQuery.data ?? []).map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label
                  htmlFor="review-supplier-name"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Supplier Name
                </label>
                <Input
                  id="review-supplier-name"
                  disabled={!isEditable}
                  value={supplierName}
                  onChange={(e) => {
                    setSupplierId(null);
                    setSupplierName(e.target.value);
                  }}
                  placeholder="Missing — enter supplier"
                  className={cn(
                    "h-9 text-xs font-medium",
                    !supplierName.trim() && "border-amber-300 bg-amber-50/60",
                  )}
                />
              </div>
              <div>
                <label
                  htmlFor="review-invoice-number"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Invoice Number
                </label>
                <Input
                  id="review-invoice-number"
                  disabled={!isEditable}
                  value={invoiceNumber}
                  onChange={(e) => setInvoiceNumber(e.target.value)}
                  placeholder="null"
                  className={cn(
                    "h-9 font-mono text-xs",
                    !invoiceNumber.trim() && "border-amber-300 bg-amber-50/60",
                  )}
                />
              </div>
              <div>
                <label
                  htmlFor="review-invoice-date"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Invoice Date
                </label>
                <Input
                  id="review-invoice-date"
                  type="date"
                  disabled={!isEditable}
                  value={invoiceDate}
                  onChange={(e) => setInvoiceDate(e.target.value)}
                  className={cn(
                    "h-9 font-mono text-xs",
                    !invoiceDate && "border-amber-300 bg-amber-50/60",
                  )}
                />
              </div>
              <div>
                <label
                  htmlFor="review-tax-total"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Tax Amount (INR)
                </label>
                <Input
                  id="review-tax-total"
                  disabled={!isEditable}
                  value={taxInr}
                  onChange={(e) => setTaxInr(e.target.value)}
                  placeholder="0.00"
                  className="h-9 font-mono text-xs"
                />
              </div>
              <div>
                <label
                  htmlFor="review-invoice-total"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Invoice Total (INR)
                </label>
                <Input
                  id="review-invoice-total"
                  disabled={!isEditable}
                  value={totalInr}
                  onChange={(e) => setTotalInr(e.target.value)}
                  placeholder="null"
                  className={cn(
                    "h-9 font-mono text-xs font-semibold",
                    !totalInr.trim() && "border-amber-300 bg-amber-50/60",
                  )}
                />
              </div>
            </div>
          </Card>

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3.5">
              <div>
                <h2 className="text-[14px] font-semibold text-slate-900">
                  Extracted Product Rows ({lines.length})
                </h2>
                <p className="text-[12px] text-slate-500">
                  Match each row to a canonical store SKU and verify quantities and totals.
                </p>
              </div>
              {isEditable && (
                <div className="flex flex-wrap items-center gap-2">
                  {highConfidenceReadyCount > 0 && (
                    <Button
                      variant="outline"
                      className="h-8 border-[#14532D]/30 px-2.5 text-xs text-[#14532D] hover:bg-[#14532D]/5"
                      onClick={verifyHighConfidenceLines}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Verify High-Confidence ({highConfidenceReadyCount})
                    </Button>
                  )}
                  {matchedReadyCount > highConfidenceReadyCount && (
                    <Button
                      variant="outline"
                      className="h-8 border-slate-300 px-2.5 text-xs text-slate-700 hover:bg-slate-50"
                      onClick={verifyAllMatchedLines}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Verify All Matched ({matchedReadyCount})
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    className="h-8 px-2.5 text-xs"
                    onClick={addManualLine}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Line
                  </Button>
                  <Button
                    variant="outline"
                    className="h-8 px-2.5 text-xs"
                    onClick={() => setSkuModalLineIndex(-1)}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    New SKU
                  </Button>
                </div>
              )}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-[12px]">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                    <th className="px-4 py-2.5">Extracted Item &amp; SKU Match</th>
                    <th className="w-20 px-2 py-2.5 text-right">Qty</th>
                    <th className="w-20 px-2 py-2.5">Unit</th>
                    <th className="w-24 px-2 py-2.5 text-right">Line Total (₹)</th>
                    <th className="w-14 px-2 py-2.5 text-center">OK</th>
                    {isEditable && <th className="w-10 px-2 py-2.5" />}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lines.map((ln, idx) => {
                    const unmatched = ln.productId === null;
                    const matchedProduct =
                      (productsQuery.data ?? []).find((p) => p.id === ln.productId) ?? null;
                    const uncertainNumeric = !ln.quantity.trim() || !ln.lineTotalInr.trim();
                    const showRawDiff =
                      matchedProduct !== null &&
                      matchedProduct.name.trim().toLowerCase() !== ln.rawProductName.trim().toLowerCase();
                    return (
                      <tr
                        key={ln.id ?? `new-${idx}`}
                        className={cn(
                          "align-top",
                          (unmatched || uncertainNumeric) && !ln.isVerified
                            ? "bg-amber-50/40"
                            : "hover:bg-slate-50/60",
                        )}
                      >
                        <td className="px-4 py-3">
                          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-[13px] font-semibold text-slate-900">
                                {ln.rawProductName}
                              </span>
                              {ln.rawPackSize && (
                                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-600">
                                  {ln.rawPackSize}
                                </span>
                              )}
                            </div>
                            {ln.productId !== null ? (
                              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                                Matched{matchedProduct ? `: ${matchedProduct.name}` : ""}
                              </span>
                            ) : ln.proposedSku !== null ? (
                              <span className="rounded-full border border-sky-200 bg-sky-50 px-2 py-0.5 text-[10px] font-semibold text-sky-800">
                                AI Suggested New SKU
                              </span>
                            ) : (
                              <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                                Unmatched
                              </span>
                            )}
                          </div>

                          <div className="flex items-center gap-1.5">
                            <select
                              aria-label={`Product SKU for line ${idx + 1}`}
                              disabled={!isEditable}
                              value={ln.productId ?? ""}
                              onChange={(e) =>
                                updateLine(idx, {
                                  productId: e.target.value ? Number(e.target.value) : null,
                                })
                              }
                              className={cn(
                                "h-8 w-full rounded border bg-white px-2 text-xs font-medium text-slate-900 disabled:opacity-60",
                                unmatched ? "border-amber-300 bg-amber-50/60" : "border-slate-200",
                              )}
                            >
                              <option value="">Select matching store product...</option>
                              {(productsQuery.data ?? []).map((p) => (
                                <option key={p.id} value={p.id}>
                                  {p.name} ({p.pack_size_label}) · {p.sku_code}
                                </option>
                              ))}
                            </select>
                            {isEditable && unmatched && (
                              <button
                                type="button"
                                onClick={() => setSkuModalLineIndex(idx)}
                                className="inline-flex h-8 shrink-0 items-center gap-1 rounded border border-[#14532D]/30 bg-white px-2.5 text-[11px] font-medium text-[#14532D] hover:bg-[#F0FDF4]"
                              >
                                <Plus className="h-3 w-3" />
                                Create Product
                              </button>
                            )}
                          </div>
                          {unmatched && ln.proposedSku && (
                            <div className="mt-2 rounded-md border border-sky-200 bg-sky-50/60 p-2.5 text-[11px]">
                              <div className="mb-1.5 flex items-center justify-between gap-2">
                                <span className="font-semibold text-sky-900">
                                  Proposed New SKU (created on approval)
                                </span>
                                <span className="font-mono text-[10px] text-sky-700">
                                  {ln.proposedSku.sku_code}
                                </span>
                              </div>
                              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
                                <Input
                                  aria-label={`Proposed SKU name for line ${idx + 1}`}
                                  disabled={!isEditable}
                                  value={ln.proposedSku.name}
                                  onChange={(e) =>
                                    updateLine(idx, {
                                      proposedSku: { ...ln.proposedSku!, name: e.target.value },
                                    })
                                  }
                                  className="col-span-2 h-7 bg-white px-2 text-[11px]"
                                  placeholder="Product name"
                                />
                                <Input
                                  aria-label={`Proposed SKU brand for line ${idx + 1}`}
                                  disabled={!isEditable}
                                  value={ln.proposedSku.brand ?? ""}
                                  onChange={(e) =>
                                    updateLine(idx, {
                                      proposedSku: {
                                        ...ln.proposedSku!,
                                        brand: e.target.value || null,
                                      },
                                    })
                                  }
                                  className="h-7 bg-white px-2 text-[11px]"
                                  placeholder="Brand"
                                />
                                <Input
                                  aria-label={`Proposed SKU pack label for line ${idx + 1}`}
                                  disabled={!isEditable}
                                  value={ln.proposedSku.pack_size_label}
                                  onChange={(e) =>
                                    updateLine(idx, {
                                      proposedSku: {
                                        ...ln.proposedSku!,
                                        pack_size_label: e.target.value,
                                      },
                                    })
                                  }
                                  className="h-7 bg-white px-2 text-[11px]"
                                  placeholder="Pack"
                                />
                              </div>
                              <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[10px] text-sky-800">
                                <span>
                                  Base pack:{" "}
                                  <strong className="font-mono">
                                    {ln.proposedSku.pack_value} {ln.proposedSku.pack_unit}
                                  </strong>
                                </span>
                                {isEditable && (
                                  <button
                                    type="button"
                                    onClick={() => updateLine(idx, { proposedSku: null, matchStatus: "NEEDS_CLARIFICATION" })}
                                    className="underline hover:text-sky-950"
                                  >
                                    Clear suggestion
                                  </button>
                                )}
                              </div>
                            </div>
                          )}
                          {(showRawDiff || ln.hasUncertainDiscount || (ln.rateHikeFlag && ln.rateHikePct !== null)) && (
                            <div className="mt-1.5 flex flex-wrap items-center gap-2 font-mono text-[10px] text-slate-400">
                              {showRawDiff && (
                                <span>
                                  AI raw #{idx + 1}: &ldquo;{ln.rawProductName}&rdquo;
                                </span>
                              )}
                              {ln.hasUncertainDiscount && (
                                <span className="rounded bg-amber-50 px-1 text-amber-700">
                                  discount: null
                                </span>
                              )}
                              {ln.rateHikeFlag && ln.rateHikePct !== null && (
                                <span
                                  className="rounded border border-amber-300 bg-amber-50 px-1.5 py-0.5 font-sans font-medium text-amber-800"
                                  title="Current normalized rate exceeds 90-day average purchase rate"
                                >
                                  Rate Hike +{ln.rateHikePct.toFixed(1)}% vs 90d avg
                                  {ln.historicalAvgRatePaise !== null
                                    ? ` (₹${(ln.historicalAvgRatePaise / 100).toFixed(2)})`
                                    : ""}
                                </span>
                              )}
                            </div>
                          )}
                        </td>

                        <td className="px-2 py-3">
                          <Input
                            aria-label={`Quantity for line ${idx + 1}`}
                            disabled={!isEditable}
                            value={ln.quantity}
                            placeholder="null"
                            onChange={(e) => updateLine(idx, { quantity: e.target.value })}
                            className={cn(
                              "h-8 px-2 text-right font-mono text-xs",
                              !ln.quantity.trim() && "border-amber-300 bg-amber-50/70",
                            )}
                          />
                        </td>
                        <td className="px-2 py-3">
                          <Input
                            aria-label={`Unit for line ${idx + 1}`}
                            disabled={!isEditable}
                            value={ln.unit}
                            placeholder="null"
                            onChange={(e) => updateLine(idx, { unit: e.target.value })}
                            className="h-8 px-2 font-mono text-xs uppercase"
                          />
                        </td>
                        <td className="px-2 py-3">
                          <Input
                            aria-label={`Line total for line ${idx + 1}`}
                            disabled={!isEditable}
                            value={ln.lineTotalInr}
                            placeholder="null"
                            onChange={(e) => updateLine(idx, { lineTotalInr: e.target.value })}
                            className={cn(
                              "h-8 px-2 text-right font-mono text-xs font-medium",
                              !ln.lineTotalInr.trim() && "border-amber-300 bg-amber-50/70",
                            )}
                          />
                        </td>
                        <td className="px-2 py-3 text-center">
                          <input
                            type="checkbox"
                            aria-label={`Verify line ${idx + 1}`}
                            disabled={!isEditable}
                            checked={ln.isVerified}
                            onChange={(e) => updateLine(idx, { isVerified: e.target.checked })}
                            className="mt-2 h-4 w-4 rounded border-slate-300 accent-[#14532D]"
                          />
                        </td>
                        {isEditable && (
                          <td className="px-2 py-3 text-center">
                            <button
                              type="button"
                              aria-label={`Remove line ${idx + 1}`}
                              onClick={() =>
                                setLines((prev) => prev.filter((_, lineIdx) => lineIdx !== idx))
                              }
                              className="mt-1.5 rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-700"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 bg-slate-50/80 px-5 py-3.5 text-xs">
              <div className="text-slate-600">
                Approval commits verified rows to{" "}
                <strong className="font-medium text-slate-900">Purchase Ledger</strong> inside a
                single atomic transaction.
              </div>
              <div className="flex items-center gap-4 font-mono">
                <span className="text-slate-500">
                  Lines Sum:{" "}
                  <strong className="text-slate-900">₹{(linesSumPaise / 100).toFixed(2)}</strong>
                </span>
                <span className="text-slate-500">
                  Invoice Total:{" "}
                  <strong className="text-slate-900">
                    ₹{targetTotalPaise !== null ? (targetTotalPaise / 100).toFixed(2) : "—"}
                  </strong>
                </span>
              </div>
            </div>
          </Card>
        </section>
      </div>

      {/* Reject Reason Modal */}
      {rejectOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="reject-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <h2 id="reject-modal-title" className="text-base font-semibold text-slate-900">
              Reject Invoice
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Rejected invoices never enter the purchase ledger.
            </p>
            <textarea
              aria-label="Rejection reason"
              rows={3}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="e.g., Duplicate bill, blurry image, or invalid vendor receipt"
              className="mt-3 w-full rounded-md border border-input bg-background p-2.5 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="outline" onClick={() => setRejectOpen(false)}>
                Cancel
              </Button>
              <Button
                className="bg-rose-700 hover:bg-rose-800"
                disabled={rejectReason.trim().length < 3 || rejectMutation.isPending}
                onClick={() => rejectMutation.mutate()}
              >
                Confirm Rejection
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Quick Create Product SKU Modal */}
      {skuModalLineIndex !== null && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-sku-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl">
            <h2 id="create-sku-title" className="text-base font-semibold text-slate-900">
              Add Canonical Product SKU
            </h2>
            <form
              className="mt-4 space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                createSkuMutation.mutate();
              }}
            >
              <div>
                <label htmlFor="sku-name" className="mb-1 block text-xs font-medium text-slate-600">
                  Product Name
                </label>
                <Input
                  id="sku-name"
                  value={newSkuName}
                  onChange={(e) => setNewSkuName(e.target.value)}
                  placeholder="Parle-G Gold Biscuits"
                  required
                />
              </div>
              <div>
                <label htmlFor="sku-brand" className="mb-1 block text-xs font-medium text-slate-600">
                  Brand (Optional)
                </label>
                <Input
                  id="sku-brand"
                  value={newSkuBrand}
                  onChange={(e) => setNewSkuBrand(e.target.value)}
                  placeholder="Parle"
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label htmlFor="sku-pack-label" className="mb-1 block text-xs font-medium text-slate-600">
                    Pack Label
                  </label>
                  <Input
                    id="sku-pack-label"
                    value={newSkuPackLabel}
                    onChange={(e) => setNewSkuPackLabel(e.target.value)}
                    placeholder="100g"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="sku-pack-val" className="mb-1 block text-xs font-medium text-slate-600">
                    Pack Value
                  </label>
                  <Input
                    id="sku-pack-val"
                    type="number"
                    step="0.001"
                    value={newSkuPackVal}
                    onChange={(e) => setNewSkuPackVal(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label htmlFor="sku-pack-unit" className="mb-1 block text-xs font-medium text-slate-600">
                    Unit
                  </label>
                  <Input
                    id="sku-pack-unit"
                    value={newSkuPackUnit}
                    onChange={(e) => setNewSkuPackUnit(e.target.value)}
                    placeholder="g / kg / ml / l"
                    required
                  />
                </div>
              </div>
              <div className="mt-4 flex justify-end gap-2">
                <Button variant="outline" onClick={() => setSkuModalLineIndex(null)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  className="bg-[#14532D] hover:bg-[#166534]"
                  disabled={createSkuMutation.isPending}
                >
                  Create SKU
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
