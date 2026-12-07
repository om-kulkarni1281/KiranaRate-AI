import { Button } from "@/components/ui/button";

interface ConfirmActionModalProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  confirmTone?: "danger" | "primary";
  pending?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function ConfirmActionModal({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  confirmTone = "primary",
  pending = false,
  onCancel,
  onConfirm,
}: ConfirmActionModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
    >
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 shadow-xl">
        <h3 id="confirm-modal-title" className="text-sm font-semibold text-slate-900">
          {title}
        </h3>
        <p className="mt-2 text-xs leading-relaxed text-slate-600">{description}</p>
        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onCancel} disabled={pending}>
            Cancel
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={onConfirm}
            disabled={pending}
            className={
              confirmTone === "danger"
                ? "bg-rose-600 text-white hover:bg-rose-700"
                : "bg-[#14532D] text-white hover:bg-[#14532D]/90"
            }
          >
            {pending ? "Applying..." : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
