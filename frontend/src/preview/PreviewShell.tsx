import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  AlertTriangle,
  BookOpen,
  Building2,
  FileText,
  LayoutDashboard,
  LineChart,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Upload,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

interface NavItem {
  label: string;
  to: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
  disabled?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { label: "Overview", to: "/preview/overview", icon: LayoutDashboard },
  { label: "Invoices", to: "/preview/invoices", icon: FileText, badge: "4" },
  { label: "Products", to: "/preview/overview#products", icon: Package, disabled: true },
  { label: "Suppliers", to: "/preview/overview#suppliers", icon: Building2, disabled: true },
  { label: "Price Intelligence", to: "/preview/overview#intel", icon: LineChart, disabled: true },
  { label: "Purchase Ledger", to: "/preview/overview#ledger", icon: BookOpen, disabled: true },
  { label: "Alerts", to: "/preview/overview#alerts", icon: AlertTriangle, badge: "3", disabled: true },
  { label: "Settings", to: "/preview/overview#settings", icon: Settings, disabled: true },
];

interface PreviewShellProps {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export function PreviewShell({ title, subtitle, actions, children }: PreviewShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* ChatGPT-Inspired Collapsible Left Sidebar */}
      <aside
        className={cn(
          "sticky top-0 flex h-screen shrink-0 flex-col border-r border-slate-200 bg-white transition-all duration-200",
          collapsed ? "w-[68px]" : "w-[244px]",
        )}
      >
        {/* Top Row: Brand + Collapse Toggle */}
        <div className="flex h-14 items-center justify-between border-b border-slate-100 px-3">
          {!collapsed && (
            <Link to="/preview/overview" className="flex items-center gap-2.5 pl-1">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#14532D] text-xs font-semibold text-white">
                K
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[14px] font-semibold tracking-tight text-slate-900">
                  KiranaIQ
                </span>
                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-500">
                  V2
                </span>
              </div>
            </Link>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={cn(
              "flex h-8 w-8 items-center justify-center rounded-md text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900",
              collapsed && "mx-auto",
            )}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive =
              (item.to === "/preview/overview" && location.pathname === "/preview/overview") ||
              (item.to === "/preview/invoices" &&
                (location.pathname === "/preview/invoices" ||
                  location.pathname === "/preview/review"));

            if (item.disabled) {
              return (
                <div
                  key={item.label}
                  title={collapsed ? `${item.label} (Phase 2/4)` : undefined}
                  className={cn(
                    "flex cursor-default items-center justify-between rounded-md px-2.5 py-2 text-[13px] font-medium text-slate-400",
                    collapsed && "justify-center px-0",
                  )}
                >
                  <div className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" />
                    {!collapsed && <span>{item.label}</span>}
                  </div>
                  {!collapsed && item.badge && (
                    <span className="rounded-full bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
                      {item.badge}
                    </span>
                  )}
                </div>
              );
            }

            return (
              <Link
                key={item.label}
                to={item.to}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center justify-between rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                  isActive
                    ? "bg-[#F0FDF4] text-[#14532D]"
                    : "text-slate-600 hover:bg-slate-100/80 hover:text-slate-900",
                  collapsed && "justify-center px-0",
                )}
              >
                <div className="flex items-center gap-2.5">
                  <Icon className={cn("h-4 w-4 shrink-0", isActive ? "text-[#14532D]" : "text-slate-500")} />
                  {!collapsed && <span>{item.label}</span>}
                </div>
                {!collapsed && item.badge && (
                  <span
                    className={cn(
                      "rounded-full px-1.5 py-0.5 font-mono text-[10px] font-medium",
                      isActive
                        ? "bg-[#DCFCE7] text-[#14532D]"
                        : "bg-slate-100 text-slate-600",
                    )}
                  >
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        {/* Store Account Footer */}
        <div className="border-t border-slate-100 p-3">
          <div className={cn("flex items-center gap-2.5", collapsed && "justify-center")}>
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-700">
              RK
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-[12px] font-medium text-slate-900">
                  Ramesh Kirana Store
                </p>
                <p className="truncate text-[11px] text-slate-500">Owner · Pune</p>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Utility & Preview Switcher Bar */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white/95 px-6 backdrop-blur-sm">
          <div className="flex items-center gap-3">
            <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
              Phase 2A Preview
            </span>
            <nav aria-label="Preview screens" className="flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 p-0.5">
              <Link
                to="/preview/overview"
                className={cn(
                  "rounded px-2.5 py-1 text-xs font-medium transition-colors",
                  location.pathname === "/preview/overview"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900",
                )}
              >
                1. Overview
              </Link>
              <Link
                to="/preview/invoices"
                className={cn(
                  "rounded px-2.5 py-1 text-xs font-medium transition-colors",
                  location.pathname === "/preview/invoices"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900",
                )}
              >
                2. Invoices
              </Link>
              <Link
                to="/preview/review"
                className={cn(
                  "rounded px-2.5 py-1 text-xs font-medium transition-colors",
                  location.pathname === "/preview/review"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900",
                )}
              >
                3. Two-Panel Review
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            <Link to="/login" className="text-xs font-medium text-slate-500 hover:text-slate-800">
              Back to App Auth
            </Link>
            <Button className="h-8 bg-[#14532D] px-3 text-xs hover:bg-[#166534]">
              <Upload className="h-3.5 w-3.5" />
              Upload Invoice
            </Button>
          </div>
        </header>

        {/* Page Body */}
        <main className="mx-auto w-full max-w-[1360px] flex-1 px-6 py-6">
          <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>
              {subtitle && <p className="mt-0.5 text-[13px] text-slate-500">{subtitle}</p>}
            </div>
            {actions && <div className="flex items-center gap-2.5">{actions}</div>}
          </div>

          {children}
        </main>
      </div>
    </div>
  );
}
