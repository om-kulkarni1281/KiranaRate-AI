import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export type ToastVariant = "success" | "error" | "warning" | "info";

export interface ToastOptions {
  title?: string;
  details?: string[];
  durationMs?: number;
  persistent?: boolean;
  dedupeKey?: string;
}

export interface ToastItem {
  id: string;
  variant: ToastVariant;
  message: string;
  title?: string;
  details?: string[];
  persistent: boolean;
  dedupeKey?: string;
}

interface ToastContextValue {
  toasts: ToastItem[];
  showToast: (variant: ToastVariant, message: string, options?: ToastOptions) => string;
  success: (message: string, options?: ToastOptions) => string;
  error: (message: string, options?: ToastOptions) => string;
  warning: (message: string, options?: ToastOptions) => string;
  info: (message: string, options?: ToastOptions) => string;
  dismiss: (id: string) => void;
  dismissByKey: (dedupeKey: string) => void;
}

const DEFAULT_DURATION_MS: Record<ToastVariant, number> = {
  success: 3500,
  info: 4000,
  warning: 6000,
  error: 6000,
};

const VARIANT_STYLES: Record<
  ToastVariant,
  { container: string; icon: React.ReactNode; role: "alert" | "status"; button: string; defaultTitle: string }
> = {
  error: {
    container: "border-rose-200 bg-rose-50 text-rose-950 shadow-2xl",
    icon: <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" aria-hidden="true" />,
    role: "alert",
    button: "bg-rose-600 text-white hover:bg-rose-700",
    defaultTitle: "Action Failed",
  },
  success: {
    container: "border-emerald-200 bg-[#F0FDF4] text-[#14532D] shadow-2xl",
    icon: <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#14532D]" aria-hidden="true" />,
    role: "status",
    button: "bg-[#14532D] text-white hover:bg-[#114224]",
    defaultTitle: "Success",
  },
  warning: {
    container: "border-amber-200 bg-amber-50 text-amber-950 shadow-2xl",
    icon: <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />,
    role: "alert",
    button: "bg-amber-600 text-white hover:bg-amber-700",
    defaultTitle: "Warning",
  },
  info: {
    container: "border-sky-200 bg-sky-50 text-sky-950 shadow-2xl",
    icon: <Info className="mt-0.5 h-5 w-5 shrink-0 text-sky-600" aria-hidden="true" />,
    role: "status",
    button: "bg-sky-700 text-white hover:bg-sky-800",
    defaultTitle: "Information",
  },
};

const NOOP_CONTEXT: ToastContextValue = {
  toasts: [],
  showToast: () => "",
  success: () => "",
  error: () => "",
  warning: () => "",
  info: () => "",
  dismiss: () => undefined,
  dismissByKey: () => undefined,
};

const ToastContext = createContext<ToastContextValue>(NOOP_CONTEXT);

function parseReadableMessage(raw: string, explicitDetails?: string[]): { summary: string; bullets: string[] } {
  if (explicitDetails && explicitDetails.length > 0) {
    return { summary: raw, bullets: explicitDetails };
  }
  const parts = raw
    .split(/\n+|;\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (parts.length <= 1) {
    return { summary: raw, bullets: [] };
  }
  return { summary: parts[0], bullets: parts.slice(1) };
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timersRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  const clearTimer = useCallback((id: string) => {
    const existing = timersRef.current.get(id);
    if (existing) {
      clearTimeout(existing);
      timersRef.current.delete(id);
    }
  }, []);

  const dismiss = useCallback(
    (id: string) => {
      clearTimer(id);
      setToasts((prev) => prev.filter((t) => t.id !== id));
    },
    [clearTimer],
  );

  const dismissByKey = useCallback(
    (dedupeKey: string) => {
      setToasts((prev) => {
        const next: ToastItem[] = [];
        for (const t of prev) {
          if (t.dedupeKey === dedupeKey) {
            clearTimer(t.id);
          } else {
            next.push(t);
          }
        }
        return next;
      });
    },
    [clearTimer],
  );

  useEffect(() => {
    const timers = timersRef.current;
    return () => {
      timers.forEach((timer) => clearTimeout(timer));
      timers.clear();
    };
  }, []);

  const showToast = useCallback(
    (variant: ToastVariant, message: string, options: ToastOptions = {}) => {
      const cleanMessage = message.trim() || "Notification";
      const persistent = Boolean(options.persistent || options.durationMs === 0);
      const durationMs = persistent ? 0 : (options.durationMs ?? DEFAULT_DURATION_MS[variant]);
      const dedupeKey = options.dedupeKey;

      let targetId = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

      setToasts((prev) => {
        const duplicate = prev.find(
          (t) =>
            (dedupeKey && t.dedupeKey === dedupeKey) ||
            (t.variant === variant && t.message === cleanMessage),
        );
        if (duplicate) {
          targetId = duplicate.id;
          clearTimer(duplicate.id);
          return prev.map((t) =>
            t.id === duplicate.id
              ? {
                  ...t,
                  variant,
                  message: cleanMessage,
                  title: options.title,
                  details: options.details,
                  persistent,
                }
              : t,
          );
        }
        const nextItem: ToastItem = {
          id: targetId,
          variant,
          message: cleanMessage,
          title: options.title,
          details: options.details,
          persistent,
          dedupeKey,
        };
        return [...prev.slice(-4), nextItem];
      });

      if (!persistent && durationMs > 0) {
        const timer = setTimeout(() => {
          dismiss(targetId);
        }, durationMs);
        timersRef.current.set(targetId, timer);
      }

      return targetId;
    },
    [clearTimer, dismiss],
  );

  const value = useMemo<ToastContextValue>(
    () => ({
      toasts,
      showToast,
      success: (msg, opts) => showToast("success", msg, opts),
      error: (msg, opts) => showToast("error", msg, opts),
      warning: (msg, opts) => showToast("warning", msg, opts),
      info: (msg, opts) => showToast("info", msg, opts),
      dismiss,
      dismissByKey,
    }),
    [toasts, showToast, dismiss, dismissByKey],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <ToastViewport toasts={toasts} onDismiss={dismiss} />
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  return useContext(ToastContext);
}

export function ToastViewport({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  useEffect(() => {
    if (toasts.length === 0) return;
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        const latest = toasts[toasts.length - 1];
        if (latest && !latest.persistent) {
          onDismiss(latest.id);
        }
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [toasts, onDismiss]);

  if (toasts.length === 0) return null;

  const latestToast = toasts[toasts.length - 1];

  const content = (
    <div
      aria-live="polite"
      aria-label="Notifications"
      onClick={(e) => {
        if (e.target === e.currentTarget && latestToast && !latestToast.persistent) {
          onDismiss(latestToast.id);
        }
      }}
      className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[1px]"
    >
      <div className="flex max-h-[85vh] w-full max-w-md flex-col gap-3 overflow-y-auto">
        {toasts.map((item) => {
          const style = VARIANT_STYLES[item.variant];
          const { summary, bullets } = parseReadableMessage(item.message, item.details);
          const visibleBullets = bullets.slice(0, 3);
          const extraCount = bullets.length - visibleBullets.length;
          const heading = item.title || style.defaultTitle;

          return (
            <div
              key={item.id}
              role={style.role}
              className={cn(
                "w-full rounded-xl border p-5 transition-all",
                style.container,
              )}
            >
              <div className="flex items-start gap-3">
                {style.icon}
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold leading-snug">{heading}</p>
                  <p className="mt-1 text-sm leading-relaxed break-words opacity-95">{summary}</p>
                  {visibleBullets.length > 0 && (
                    <ul className="mt-2 list-disc space-y-1 pl-4 text-xs opacity-90">
                      {visibleBullets.map((b, idx) => (
                        <li key={idx} className="break-words">
                          {b}
                        </li>
                      ))}
                      {extraCount > 0 && <li>+{extraCount} more issue(s)</li>}
                    </ul>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => onDismiss(item.id)}
                  aria-label="Dismiss notification"
                  className="shrink-0 rounded-md p-1 opacity-70 transition-colors hover:bg-black/5 hover:opacity-100"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="mt-4 flex justify-end">
                <button
                  type="button"
                  onClick={() => onDismiss(item.id)}
                  className={cn(
                    "inline-flex h-8 items-center justify-center rounded-lg px-3.5 text-xs font-medium transition-colors",
                    style.button,
                  )}
                >
                  {item.persistent ? "Acknowledge" : "OK"}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );

  if (typeof document !== "undefined") {
    return createPortal(content, document.body);
  }
  return content;
}
