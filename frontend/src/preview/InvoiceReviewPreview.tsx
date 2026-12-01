import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Contrast,
  Plus,
  RotateCcw,
  RotateCw,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PreviewShell } from "@/preview/PreviewShell";
import {
  PREVIEW_REVIEW_LINES,
  PREVIEW_SKU_CATALOG,
  type PreviewReviewLine,
} from "@/preview/mockData";

export function InvoiceReviewPreview() {
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);
  const [highContrast, setHighContrast] = useState(false);

  const [reviewStatus, setReviewStatus] = useState<"PENDING_REVIEW" | "POSTED" | "REJECTED">(
    "PENDING_REVIEW",
  );
  const [previewFeedback, setPreviewFeedback] = useState<string | null>(null);

  const [supplier, setSupplier] = useState("Shree Ganesh Agencies");
  const [invoiceNumber, setInvoiceNumber] = useState("SGA/26-27/4812");
  const [invoiceDate, setInvoiceDate] = useState("2026-12-01");
  const [taxTotal, setTaxTotal] = useState("740.00");
  const [invoiceTotal, setInvoiceTotal] = useState("14820.00");
  const [lines, setLines] = useState<PreviewReviewLine[]>(PREVIEW_REVIEW_LINES);

  function updateLine(id: number, patch: Partial<PreviewReviewLine>) {
    setLines((prev) => prev.map((line) => (line.id === id ? { ...line, ...patch } : line)));
  }

  function resetViewer() {
    setZoom(100);
    setRotation(0);
    setHighContrast(false);
  }

  const verifiedCount = lines.filter((l) => l.verified && l.matchedSku).length;
  const computedSum = lines.reduce((sum, l) => sum + (parseFloat(l.lineTotalInr) || 0), 0);
  const targetTotal = parseFloat(invoiceTotal) || 0;
  const balanced = Math.abs(computedSum - targetTotal) < 0.01;

  return (
    <PreviewShell
      title="Invoice Verification"
      subtitle="Verify AI-extracted fields against the original receipt before atomic ledger posting."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/preview/invoices"
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Invoices
          </Link>
          <Button
            variant="outline"
            className="h-9 px-3 text-xs"
            onClick={() =>
              setPreviewFeedback(
                "Preview simulation: draft edits retained in browser state only (no database written).",
              )
            }
          >
            Save Draft
          </Button>
          <Button
            variant="outline"
            className="h-9 border-rose-200 px-3 text-xs text-rose-700 hover:bg-rose-50"
            onClick={() => {
              setReviewStatus("REJECTED");
              setPreviewFeedback(
                "Preview simulation: invoice marked REJECTED in browser state only (no database written).",
              );
            }}
          >
            <X className="h-3.5 w-3.5" />
            Reject Invoice
          </Button>
          <Button
            className="h-9 bg-[#14532D] px-3.5 text-xs hover:bg-[#166534]"
            onClick={() => {
              setReviewStatus("POSTED");
              setPreviewFeedback(
                `Preview simulation: ${verifiedCount} verified row(s) would be posted atomically to Purchase Ledger (no database written).`,
              );
            }}
          >
            <Check className="h-3.5 w-3.5" />
            Approve &amp; Post to Ledger
          </Button>
        </div>
      }
    >
      {previewFeedback && (
        <div
          role="status"
          className="mb-4 flex items-center justify-between gap-2 rounded-md border border-emerald-200 bg-[#F0FDF4] px-4 py-2 text-xs text-[#14532D]"
        >
          <span>{previewFeedback}</span>
          <button
            type="button"
            onClick={() => {
              setReviewStatus("PENDING_REVIEW");
              setPreviewFeedback(null);
            }}
            className="font-medium underline"
          >
            Reset preview state
          </button>
        </div>
      )}

      {/* Status Strip */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono font-medium text-slate-900">INV-2026-1042</span>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-medium",
              reviewStatus === "POSTED" && "border-emerald-200 bg-emerald-50 text-[#14532D]",
              reviewStatus === "REJECTED" && "border-rose-200 bg-rose-50 text-rose-800",
              reviewStatus === "PENDING_REVIEW" && "border-amber-200 bg-amber-50 text-amber-800",
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                reviewStatus === "POSTED" && "bg-[#166534]",
                reviewStatus === "REJECTED" && "bg-rose-500",
                reviewStatus === "PENDING_REVIEW" && "bg-amber-500",
              )}
            />
            {reviewStatus}
          </span>
          <span className="text-slate-500">
            Source: Web Upload · AI Model: Gemini Flash · Never auto-approved
          </span>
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
              balanced ? "text-[#14532D]" : "text-amber-700",
            )}
          >
            {balanced ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <AlertCircle className="h-3.5 w-3.5" />
            )}
            {balanced ? "Total Balanced" : "Check Total"}
          </span>
        </div>
      </div>

      {/* Two-Panel Workspace */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* LEFT PANEL: Original Invoice Viewer */}
        <section className="flex flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] xl:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
            <span className="text-xs font-semibold text-slate-800">Original Invoice Document</span>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(60, z - 15))}
                title="Zoom out"
                aria-label="Zoom out"
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <span className="w-11 text-center font-mono text-[11px] text-slate-600">{zoom}%</span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(180, z + 15))}
                title="Zoom in"
                aria-label="Zoom in"
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setRotation((r) => (r + 90) % 360)}
                title="Rotate 90°"
                aria-label="Rotate 90 degrees"
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <RotateCw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setHighContrast((c) => !c)}
                title="Toggle thermal receipt high-contrast"
                aria-label="Toggle high contrast"
                aria-pressed={highContrast}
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
                onClick={resetViewer}
                title="Reset viewer"
                aria-label="Reset viewer"
                className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="flex min-h-[560px] flex-1 items-start justify-center overflow-auto bg-slate-100/90 p-5">
            <div
              className="w-full max-w-[420px] origin-top rounded border border-slate-300 bg-[#FFFDF9] p-5 font-mono text-[11px] text-slate-800 shadow-md transition-transform duration-150"
              style={{
                transform: `scale(${zoom / 100}) rotate(${rotation}deg)`,
                filter: highContrast ? "contrast(165%) grayscale(100%)" : "none",
              }}
            >
              <div className="border-b border-dashed border-slate-400 pb-3 text-center">
                <p className="text-[13px] font-bold tracking-wide text-slate-900">
                  SHREE GANESH AGENCIES
                </p>
                <p className="text-[10px] text-slate-600">
                  Wholesale FMCG &amp; Kirana Distributors · Market Yard, Pune
                </p>
                <p className="text-[10px] text-slate-600">GSTIN: 27AABCS1429B1Z5</p>
              </div>

              <div className="my-2.5 flex justify-between border-b border-dashed border-slate-300 pb-2 text-[10px]">
                <div>
                  <div>TAX INVOICE: SGA/26-27/4812</div>
                  <div>BUYER: RAMESH KIRANA STORE</div>
                </div>
                <div className="text-right">
                  <div>DATE: 01-12-2026</div>
                  <div>CREDIT: 7 DAYS</div>
                </div>
              </div>

              <table className="w-full text-[10px]">
                <thead>
                  <tr className="border-b border-slate-400 text-left">
                    <th className="py-1">ITEM DESCRIPTION</th>
                    <th className="py-1 text-right">QTY</th>
                    <th className="py-1 text-right">RATE</th>
                    <th className="py-1 text-right">AMT</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-dotted divide-slate-300">
                  <tr>
                    <td className="py-1.5">AASHIRVAAD CHAKKI ATTA 10KG</td>
                    <td className="py-1.5 text-right">10</td>
                    <td className="py-1.5 text-right">405.00</td>
                    <td className="py-1.5 text-right">4020.00</td>
                  </tr>
                  <tr>
                    <td className="py-1.5">FORTUNE SUNLITE REF OIL 1L</td>
                    <td className="py-1.5 text-right">24</td>
                    <td className="py-1.5 text-right">129.00</td>
                    <td className="py-1.5 text-right">3048.00</td>
                  </tr>
                  <tr>
                    <td className="py-1.5">PARLE-G GOLD 100GM OUTER</td>
                    <td className="py-1.5 text-right">50</td>
                    <td className="py-1.5 text-right">46.00</td>
                    <td className="py-1.5 text-right">2300.00</td>
                  </tr>
                  <tr>
                    <td className="py-1.5">TATA SALT IODIZED 1KG PKT</td>
                    <td className="py-1.5 text-right">40</td>
                    <td className="py-1.5 text-right">24.50</td>
                    <td className="py-1.5 text-right">980.00</td>
                  </tr>
                  <tr>
                    <td className="py-1.5">SURF EXCEL EASY WASH 1KG</td>
                    <td className="py-1.5 text-right">20</td>
                    <td className="py-1.5 text-right">128.00</td>
                    <td className="py-1.5 text-right">2560.00</td>
                  </tr>
                  <tr>
                    <td className="py-1.5">RED LABEL NATURAL CARE 500G</td>
                    <td className="py-1.5 text-right">8</td>
                    <td className="py-1.5 text-right">239.00</td>
                    <td className="py-1.5 text-right">1912.00</td>
                  </tr>
                </tbody>
              </table>

              <div className="mt-3 space-y-1 border-t border-dashed border-slate-400 pt-2.5 text-[10px]">
                <div className="flex justify-between">
                  <span>TAXABLE VALUE</span>
                  <span>14,080.00</span>
                </div>
                <div className="flex justify-between">
                  <span>CGST + SGST (INCL.)</span>
                  <span>740.00</span>
                </div>
                <div className="flex justify-between border-t border-slate-400 pt-1 text-[12px] font-bold text-slate-900">
                  <span>GRAND TOTAL (INR)</span>
                  <span>₹14,820.00</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* RIGHT PANEL: Editable AI-Extracted Details */}
        <section className="flex flex-col gap-4 xl:col-span-7">
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
            <div className="mb-3.5 flex items-center justify-between">
              <h2 className="text-[14px] font-semibold text-slate-900">
                Invoice Header &amp; Supplier Confirmation
              </h2>
              <span className="rounded bg-[#F0FDF4] px-2 py-0.5 text-[11px] font-medium text-[#14532D]">
                Supplier Matched
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label
                  htmlFor="review-supplier"
                  className="mb-1 block text-[11px] font-medium text-slate-500"
                >
                  Confirmed Supplier
                </label>
                <Input
                  id="review-supplier"
                  value={supplier}
                  onChange={(e) => setSupplier(e.target.value)}
                  className="h-9 text-xs font-medium"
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
                  value={invoiceNumber}
                  onChange={(e) => setInvoiceNumber(e.target.value)}
                  className="h-9 font-mono text-xs"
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
                  value={invoiceDate}
                  onChange={(e) => setInvoiceDate(e.target.value)}
                  className="h-9 font-mono text-xs"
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
                  value={taxTotal}
                  onChange={(e) => setTaxTotal(e.target.value)}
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
                  value={invoiceTotal}
                  onChange={(e) => setInvoiceTotal(e.target.value)}
                  className="h-9 font-mono text-xs font-semibold"
                />
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3.5">
              <div>
                <h2 className="text-[14px] font-semibold text-slate-900">
                  Extracted Product Rows ({lines.length})
                </h2>
                <p className="text-[12px] text-slate-500">
                  Unreadable fields remain null/blank — match each row to a canonical store SKU.
                </p>
              </div>
              <Button
                variant="outline"
                className="h-8 px-2.5 text-xs"
                onClick={() =>
                  setPreviewFeedback(
                    "Preview simulation: inline New Product SKU modal opens here in Phase 3.",
                  )
                }
              >
                <Plus className="h-3.5 w-3.5" />
                New Product SKU
              </Button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-[12px]">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                    <th className="px-4 py-2.5">Matched Product / Raw Line</th>
                    <th className="w-16 px-2 py-2.5 text-right">Qty</th>
                    <th className="w-20 px-2 py-2.5">Unit</th>
                    <th className="w-24 px-2 py-2.5 text-right">Rate (₹)</th>
                    <th className="w-20 px-2 py-2.5 text-right">Disc (₹)</th>
                    <th className="w-24 px-2 py-2.5 text-right">Total (₹)</th>
                    <th className="w-14 px-3 py-2.5 text-center">OK</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lines.map((line) => (
                    <tr
                      key={line.id}
                      className={cn(
                        "align-top transition-colors",
                        line.needsAttention && !line.verified
                          ? "bg-amber-50/40"
                          : "hover:bg-slate-50/60",
                      )}
                    >
                      <td className="px-4 py-3">
                        {line.matchedProductLabel ? (
                          <div className="flex items-center gap-2">
                            <select
                              aria-label={`Product SKU for line ${line.lineNumber}`}
                              value={line.matchedSku ?? ""}
                              onChange={(e) => {
                                const selected = PREVIEW_SKU_CATALOG.find(
                                  (opt) => opt.sku === e.target.value,
                                );
                                updateLine(line.id, {
                                  matchedSku: e.target.value,
                                  matchedProductLabel:
                                    selected?.label ?? line.matchedProductLabel,
                                });
                              }}
                              className="h-8 w-full rounded border border-slate-200 bg-white px-2 text-xs font-medium text-slate-900"
                            >
                              {PREVIEW_SKU_CATALOG.map((opt) => (
                                <option key={opt.sku} value={opt.sku}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                            <span className="shrink-0 rounded bg-[#F0FDF4] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#14532D]">
                              {line.matchConfidence}%
                            </span>
                          </div>
                        ) : (
                          <div className="flex items-center gap-2">
                            <span className="inline-flex h-8 flex-1 items-center rounded border border-amber-300 bg-amber-50 px-2.5 text-xs font-medium text-amber-800">
                              Unmatched SKU — Select or add product
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                updateLine(line.id, {
                                  matchedSku: "RED-TEA-500G",
                                  matchedProductLabel: "Red Label Natural Care Tea (500g Pack)",
                                  matchConfidence: 100,
                                  needsAttention: false,
                                })
                              }
                              className="inline-flex h-8 shrink-0 items-center gap-1 rounded border border-slate-200 bg-white px-2 text-[11px] font-medium text-[#14532D] hover:bg-slate-50"
                            >
                              <Plus className="h-3 w-3" />
                              Add SKU
                            </button>
                          </div>
                        )}
                        <div className="mt-1 font-mono text-[10px] text-slate-400">
                          Raw #{line.lineNumber}: &ldquo;{line.rawDescription}&rdquo; · Pack:{" "}
                          {line.rawPackSize}
                        </div>
                      </td>

                      <td className="px-2 py-3">
                        <Input
                          aria-label={`Quantity for line ${line.lineNumber}`}
                          value={line.quantity}
                          onChange={(e) => updateLine(line.id, { quantity: e.target.value })}
                          className="h-8 px-2 text-right font-mono text-xs"
                        />
                      </td>
                      <td className="px-2 py-3">
                        <Input
                          aria-label={`Unit for line ${line.lineNumber}`}
                          value={line.unit}
                          onChange={(e) => updateLine(line.id, { unit: e.target.value })}
                          className="h-8 px-2 font-mono text-xs uppercase"
                        />
                      </td>
                      <td className="px-2 py-3">
                        <Input
                          aria-label={`Rate for line ${line.lineNumber}`}
                          value={line.printedRateInr}
                          onChange={(e) => updateLine(line.id, { printedRateInr: e.target.value })}
                          className="h-8 px-2 text-right font-mono text-xs"
                        />
                      </td>
                      <td className="px-2 py-3">
                        <Input
                          aria-label={`Discount for line ${line.lineNumber}`}
                          value={line.discountInr}
                          placeholder="null"
                          onChange={(e) => updateLine(line.id, { discountInr: e.target.value })}
                          className={cn(
                            "h-8 px-2 text-right font-mono text-xs",
                            line.discountInr === "" && "border-amber-300 bg-amber-50/70",
                          )}
                        />
                      </td>
                      <td className="px-2 py-3">
                        <Input
                          aria-label={`Line total for line ${line.lineNumber}`}
                          value={line.lineTotalInr}
                          onChange={(e) => updateLine(line.id, { lineTotalInr: e.target.value })}
                          className="h-8 px-2 text-right font-mono text-xs font-medium"
                        />
                      </td>
                      <td className="px-3 py-3 text-center">
                        <input
                          type="checkbox"
                          aria-label={`Verify line ${line.lineNumber}`}
                          checked={line.verified}
                          onChange={(e) => updateLine(line.id, { verified: e.target.checked })}
                          className="mt-2 h-4 w-4 rounded border-slate-300 accent-[#14532D]"
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 bg-slate-50/80 px-5 py-3.5 text-xs">
              <div className="text-slate-600">
                Approving commits verified rows to{" "}
                <strong className="font-medium text-slate-900">Purchase Ledger</strong> in one
                atomic transaction &amp; runs supplier rate comparison.
              </div>
              <div className="flex items-center gap-4 font-mono">
                <span className="text-slate-500">
                  Lines Sum:{" "}
                  <strong className="text-slate-900">₹{computedSum.toFixed(2)}</strong>
                </span>
                <span className="text-slate-500">
                  Invoice Total:{" "}
                  <strong className="text-slate-900">₹{targetTotal.toFixed(2)}</strong>
                </span>
              </div>
            </div>
          </div>
        </section>
      </div>
    </PreviewShell>
  );
}
