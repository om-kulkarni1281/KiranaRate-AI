import React from "react";
import {
  ArrowDownRight,
  BarChart3,
  CheckCircle2,
  FileText,
  ShieldCheck,
  Store,
  TrendingDown,
} from "lucide-react";

interface AuthLayoutProps {
  children: React.ReactNode;
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 lg:flex-row">
      {/* Left Branding & Product Preview Panel */}
      <aside className="relative flex flex-col justify-between overflow-hidden bg-gradient-to-br from-[#0B2919] via-[#113D25] to-[#14532D] px-6 py-6 text-white sm:px-10 sm:py-8 lg:w-[52%] lg:px-12 lg:py-10">
        {/* Subtle grid accent */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-[0.07]"
          style={{
            backgroundImage:
              "linear-gradient(to right, #ffffff 1px, transparent 1px), linear-gradient(to bottom, #ffffff 1px, transparent 1px)",
            backgroundSize: "36px 36px",
          }}
        />

        {/* Brand Header */}
        <div className="relative z-10 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/15 bg-white/10 text-emerald-200 shadow-sm">
              <Store className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-semibold tracking-tight text-white">KiranaIQ</span>
                <span className="rounded-full border border-emerald-300/25 bg-emerald-400/10 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-emerald-200">
                  V2
                </span>
              </div>
              <p className="text-xs text-emerald-100/70">Retail Procurement Intelligence</p>
            </div>
          </div>

          <div className="hidden items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] text-emerald-100/80 sm:flex">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-300" />
            <span>Human-Verified Ledger</span>
          </div>
        </div>

        {/* Hero Copy + Compact Mobile Intro */}
        <div className="relative z-10 my-6 lg:my-0">
          <h1 className="max-w-lg text-2xl font-semibold tracking-tight text-white sm:text-3xl lg:text-4xl lg:leading-[1.15]">
            Smarter Purchasing. Better Business.
          </h1>
          <p className="mt-3 max-w-md text-sm leading-relaxed text-emerald-100/80">
            Scan supplier bills in seconds, compare historical wholesale rates across distributors,
            and keep every rupee in your purchase ledger verified.
          </p>

          {/* Dashboard-Inspired Visual Preview (Desktop / Large Tablet) */}
          <div className="mt-8 hidden space-y-3 lg:block">
            {/* Purchase Analytics + Spend Trend */}
            <div className="rounded-xl border border-white/12 bg-white/[0.06] p-4 shadow-lg backdrop-blur-sm">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-medium text-emerald-100/85">
                  <BarChart3 className="h-4 w-4 text-emerald-300" />
                  <span>Verified Purchase Analytics</span>
                </div>
                <span className="rounded-md bg-emerald-400/15 px-2 py-0.5 font-mono text-[11px] font-medium text-emerald-200">
                  Last 30 Days
                </span>
              </div>
              <div className="mt-3 flex items-end justify-between gap-4">
                <div>
                  <p className="text-2xl font-semibold tracking-tight text-white">₹1,84,920</p>
                  <p className="mt-0.5 flex items-center gap-1 text-xs text-emerald-200/80">
                    <TrendingDown className="h-3.5 w-3.5 text-emerald-300" />
                    <span>4.8% lower unit cost vs prior cycle</span>
                  </p>
                </div>
                <div className="flex h-11 items-end gap-1.5" aria-hidden="true">
                  {[38, 52, 44, 68, 60, 82, 74].map((h, idx) => (
                    <span
                      key={idx}
                      className="w-2.5 rounded-t bg-emerald-300/75"
                      style={{ height: `${h}%` }}
                    />
                  ))}
                </div>
              </div>
            </div>

            {/* Two-Column Intelligence & Invoice Status */}
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-white/12 bg-white/[0.06] p-3.5 backdrop-blur-sm">
                <div className="flex items-center justify-between text-[11px] text-emerald-100/75">
                  <span>Supplier Comparison</span>
                  <span className="inline-flex items-center gap-0.5 font-medium text-emerald-300">
                    <ArrowDownRight className="h-3 w-3" />
                    Save ₹14/unit
                  </span>
                </div>
                <p className="mt-2 truncate text-xs font-medium text-white">
                  Fortune Sunflower Oil 1L
                </p>
                <div className="mt-2 space-y-1 text-[11px]">
                  <div className="flex items-center justify-between text-emerald-200">
                    <span>Shree Ganesh Wholesale</span>
                    <span className="font-mono font-semibold">₹128.00</span>
                  </div>
                  <div className="flex items-center justify-between text-emerald-100/60">
                    <span>Metro Cash &amp; Carry</span>
                    <span className="font-mono">₹142.00</span>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-white/12 bg-white/[0.06] p-3.5 backdrop-blur-sm">
                <div className="flex items-center justify-between text-[11px] text-emerald-100/75">
                  <span className="flex items-center gap-1.5">
                    <FileText className="h-3.5 w-3.5 text-emerald-300" />
                    Invoice Pipeline
                  </span>
                </div>
                <div className="mt-2.5 space-y-2 text-[11px]">
                  <div className="flex items-center justify-between rounded-md bg-white/[0.06] px-2.5 py-1.5">
                    <span className="font-mono text-white">INV-4092</span>
                    <span className="inline-flex items-center gap-1 text-emerald-300">
                      <CheckCircle2 className="h-3 w-3" />
                      Posted
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded-md bg-white/[0.06] px-2.5 py-1.5">
                    <span className="font-mono text-white">INV-4093</span>
                    <span className="text-amber-200">Needs Review</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="relative z-10 hidden items-center justify-between border-t border-white/10 pt-4 text-xs text-emerald-100/65 lg:flex">
          <span>Isolated Store Workspaces · Encrypted Backups</span>
          <span>KiranaIQ Procurement</span>
        </div>
      </aside>

      {/* Right Authentication Panel */}
      <main className="flex flex-1 items-center justify-center px-4 py-8 sm:px-8 lg:w-[48%] lg:px-12 lg:py-10">
        <div className="w-full max-w-[440px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-sm sm:p-8">
          {children}
        </div>
      </main>
    </div>
  );
}
