import { StatusBadge, type BadgeTone } from "@/components/ui/badge";
import type { InvoiceStatus } from "@/types/invoices";

const STATUS_META: Record<InvoiceStatus, { label: string; tone: BadgeTone }> = {
  QUEUED: { label: "Queued", tone: "neutral" },
  SCANNING: { label: "Scanning", tone: "info" },
  PENDING_REVIEW: { label: "Needs Review", tone: "warning" },
  APPROVED: { label: "Approved", tone: "success" },
  POSTED: { label: "Posted", tone: "success" },
  REJECTED: { label: "Rejected", tone: "neutral" },
  SCAN_FAILED: { label: "Scan Failed", tone: "danger" },
};

export function InvoiceStatusBadge({ status }: { status: InvoiceStatus }) {
  const cfg = STATUS_META[status] ?? { label: status, tone: "neutral" as BadgeTone };
  return (
    <StatusBadge tone={cfg.tone} withDot>
      {cfg.label}
    </StatusBadge>
  );
}
