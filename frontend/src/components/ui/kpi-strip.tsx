import { cn } from "@/lib/utils";

export interface KpiMetricItem {
  label: string;
  value: string;
  subtext: string;
  tag?: string;
  tagTone?: "positive" | "warning" | "neutral";
}

export function KpiStrip({
  items,
  className,
}: {
  items: KpiMetricItem[];
  className?: string;
}) {
  return (
    <section
      aria-label="Key metrics"
      className={cn(
        "grid grid-cols-1 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4",
        className,
      )}
    >
      {items.map((item) => (
        <div key={item.label} className="p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[12px] font-medium text-slate-500">{item.label}</span>
            {item.tag && (
              <span
                className={cn(
                  "rounded px-1.5 py-0.5 font-mono text-[11px] font-medium",
                  item.tagTone === "positive" && "bg-[#F0FDF4] text-[#14532D]",
                  item.tagTone === "warning" && "bg-amber-50 text-amber-800",
                  (!item.tagTone || item.tagTone === "neutral") && "bg-slate-100 text-slate-600",
                )}
              >
                {item.tag}
              </span>
            )}
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold tracking-tight tabular-nums text-slate-900">
            {item.value}
          </div>
          <p className="mt-1 text-[12px] text-slate-500">{item.subtext}</p>
        </div>
      ))}
    </section>
  );
}
