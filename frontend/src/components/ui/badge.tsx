import React from "react";
import { cn } from "@/lib/utils";

export type BadgeTone =
  | "neutral"
  | "success"
  | "warning"
  | "danger"
  | "info";

const TONE_MAP: Record<BadgeTone, { pill: string; dot: string }> = {
  neutral: {
    pill: "border-slate-200 bg-slate-50 text-slate-700",
    dot: "bg-slate-400",
  },
  success: {
    pill: "border-emerald-200 bg-emerald-50 text-[#14532D]",
    dot: "bg-[#166534]",
  },
  warning: {
    pill: "border-amber-200 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  danger: {
    pill: "border-rose-200 bg-rose-50 text-rose-800",
    dot: "bg-rose-500",
  },
  info: {
    pill: "border-sky-200 bg-sky-50 text-sky-800",
    dot: "bg-sky-500",
  },
};

export interface StatusBadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  withDot?: boolean;
}

export function StatusBadge({
  tone = "neutral",
  withDot = false,
  className,
  children,
  ...props
}: StatusBadgeProps) {
  const styles = TONE_MAP[tone];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
        styles.pill,
        className,
      )}
      {...props}
    >
      {withDot && <span className={cn("h-1.5 w-1.5 rounded-full", styles.dot)} />}
      {children}
    </span>
  );
}
