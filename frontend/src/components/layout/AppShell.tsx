import React, { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  Building2,
  ChevronDown,
  FileText,
  KeyRound,
  LayoutDashboard,
  LineChart,
  LogOut,
  Menu,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  User as UserIcon,
  X,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { ChangePasswordModal } from "@/components/auth/ChangePasswordModal";
import { FirstLoginTelegramModal } from "@/components/telegram/FirstLoginTelegramModal";
import { authApi, notificationsApi } from "@/lib/api";
import { cn } from "@/lib/utils";

const SIDEBAR_STORAGE_KEY = "kiranaiq_v2_sidebar_collapsed";

export interface AppNavItem {
  label: string;
  labelKey: string;
  to: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const APP_NAV_ITEMS: AppNavItem[] = [
  { label: "Overview", labelKey: "nav.overview", to: "/", icon: LayoutDashboard },
  { label: "Invoices", labelKey: "nav.invoices", to: "/invoices", icon: FileText },
  { label: "Products", labelKey: "nav.products", to: "/products", icon: Package },
  { label: "Suppliers", labelKey: "nav.suppliers", to: "/suppliers", icon: Building2 },
  { label: "Price Intelligence", labelKey: "nav.intelligence", to: "/intelligence", icon: LineChart },
  { label: "Purchase Ledger", labelKey: "nav.ledger", to: "/ledger", icon: BookOpen },
  { label: "Alerts", labelKey: "nav.alerts", to: "/alerts", icon: AlertTriangle },
  { label: "Settings", labelKey: "nav.settings", to: "/settings", icon: Settings },
];

function getInitialCollapsedState(): boolean {
  try {
    const saved = window.localStorage.getItem(SIDEBAR_STORAGE_KEY);
    if (saved !== null) return saved === "true";
    // Compact by default on tablet viewports (768px..1023px)
    return window.innerWidth >= 768 && window.innerWidth < 1024;
  } catch {
    return false;
  }
}

export function AppShell() {
  const { user, logout, impersonating, impersonatedStoreName, refreshStatus } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState<boolean>(getInitialCollapsedState);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [changePasswordOpen, setChangePasswordOpen] = useState(false);
  const telegramSessionKey = `kiranaiq_telegram_modal_dismissed:${user?.id ?? "anon"}`;
  const [telegramModalDismissed, setTelegramModalDismissed] = useState<boolean>(() => {
    try {
      return window.sessionStorage.getItem(telegramSessionKey) === "1";
    } catch {
      return false;
    }
  });
  const profileMenuRef = useRef<HTMLDivElement>(null);

  const isStoreOwner = (user?.role ?? "").toUpperCase() === "STORE_OWNER";
  const prefQuery = useQuery({
    queryKey: ["notification-preferences"],
    queryFn: notificationsApi.getPreferences,
    enabled: isStoreOwner && !impersonating,
    retry: false,
  });

  useEffect(() => {
    try {
      setTelegramModalDismissed(window.sessionStorage.getItem(telegramSessionKey) === "1");
    } catch {
      setTelegramModalDismissed(false);
    }
  }, [telegramSessionKey]);

  const showFirstLoginTelegramModal =
    isStoreOwner &&
    !impersonating &&
    !telegramModalDismissed &&
    prefQuery.isSuccess &&
    prefQuery.data.telegram_connected === false &&
    !prefQuery.data.telegram_onboarding_deferred;

  useEffect(() => {
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(collapsed));
    } catch {
      // Ignore storage errors
    }
  }, [collapsed]);

  // Close mobile drawer and profile menu on route change
  useEffect(() => {
    setMobileOpen(false);
    setProfileMenuOpen(false);
  }, [location.pathname]);

  // Close profile dropdown on outside click
  useEffect(() => {
    if (!profileMenuOpen) return;
    function handleOutsideClick(e: MouseEvent) {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setProfileMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [profileMenuOpen]);

  // Lock background scrolling when mobile drawer is open
  useEffect(() => {
    if (!mobileOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [mobileOpen]);

  // Keyboard shortcut: Ctrl+B / Cmd+B to toggle sidebar, Escape closes mobile drawer
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        if (window.innerWidth < 768) {
          setMobileOpen((prev) => !prev);
        } else {
          setCollapsed((prev) => !prev);
        }
      } else if (e.key === "Escape") {
        setMobileOpen(false);
        setProfileMenuOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  function isRouteActive(to: string): boolean {
    if (to === "/") return location.pathname === "/";
    return location.pathname === to || location.pathname.startsWith(`${to}/`);
  }

  const activeNav = APP_NAV_ITEMS.find((item) => isRouteActive(item.to)) ?? APP_NAV_ITEMS[0];
  const displayName =
    user?.owner_name?.trim() || user?.store_name?.trim() || "Store Owner";
  const nameParts = displayName.split(/\s+/).filter(Boolean);
  const userInitials =
    nameParts.length >= 2
      ? `${nameParts[0].charAt(0)}${nameParts[nameParts.length - 1].charAt(0)}`.toUpperCase()
      : displayName.slice(0, 2).toUpperCase();

  function renderNavLinks(isCompact: boolean, onNavigate?: () => void) {
    return APP_NAV_ITEMS.map((item) => {
      const Icon = item.icon;
      const active = isRouteActive(item.to);
      return (
        <Link
          key={item.to}
          to={item.to}
          onClick={onNavigate}
          aria-current={active ? "page" : undefined}
          className={cn(
            "group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all duration-200 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]/70 focus-visible:ring-offset-1",
            active
              ? "bg-[#F0FDF4] font-semibold text-[#14532D] shadow-xs ring-1 ring-[#14532D]/15"
              : cn(
                  "text-slate-600 hover:bg-slate-100/90 hover:text-slate-900 hover:shadow-[0_2px_8px_-2px_rgba(15,23,42,0.08)]",
                  isCompact ? "hover:scale-[1.04]" : "hover:translate-x-1",
                ),
            isCompact && "justify-center px-0",
          )}
        >
          <Icon
            className={cn(
              "h-4 w-4 shrink-0 transition-transform duration-200 ease-out",
              active
                ? "text-[#14532D]"
                : "text-slate-500 group-hover:scale-105 group-hover:text-slate-800",
            )}
          />
          {!isCompact && <span className="truncate transition-colors duration-200">{item.label}</span>}
          {isCompact && (
            <span
              role="tooltip"
              className="pointer-events-none absolute left-full z-40 ml-2.5 hidden whitespace-nowrap rounded-md bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-white shadow-md group-hover:block"
            >
              {item.label}
            </span>
          )}
        </Link>
      );
    });
  }

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Desktop & Tablet Collapsible Sidebar */}
      <aside
        aria-label="Primary navigation"
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-slate-200 bg-white transition-all duration-200 md:flex",
          collapsed ? "w-[68px]" : "w-[244px]",
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-100 px-3">
          {!collapsed && (
            <Link to="/" className="flex items-center gap-2.5 pl-1">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#14532D] text-xs font-semibold text-white">
                K
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[14px] font-semibold tracking-tight text-slate-900">
                  KiranaIQ
                </span>
              </div>
            </Link>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            title={collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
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

        <nav className="flex-1 space-y-1 overflow-y-auto overflow-x-visible px-2.5 py-3">
          {renderNavLinks(collapsed)}
        </nav>

        <div className="border-t border-slate-100 p-2.5">
          <div
            className={cn(
              "flex items-center gap-2.5 rounded-md px-1.5 py-1.5",
              collapsed && "justify-center px-0",
            )}
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#F0FDF4] text-xs font-semibold text-[#14532D]">
              {userInitials}
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-[12px] font-medium text-slate-900">
                  {user?.store_name || displayName}
                </p>
                <p className="truncate text-[11px] text-slate-500">
                  {user?.email ?? ""}
                </p>
              </div>
            )}
            {!collapsed && (
              <button
                type="button"
                onClick={() => void logout()}
                title="Sign out"
                aria-label="Sign out"
                className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          {collapsed && (
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign out"
              aria-label="Sign out"
              className="mt-1.5 flex w-full items-center justify-center rounded-md p-2 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            >
              <LogOut className="h-4 w-4" />
            </button>
          )}
        </div>
      </aside>

      {/* Mobile Slide-Out Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-slate-900/35 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex h-full w-64 flex-col bg-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-100 px-4">
              <Link to="/" className="flex items-center gap-2" onClick={() => setMobileOpen(false)}>
                <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#14532D] text-xs font-semibold text-white">
                  K
                </div>
                <span className="text-[14px] font-semibold text-slate-900">KiranaIQ</span>
              </Link>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileOpen(false)}
                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
              {renderNavLinks(false, () => setMobileOpen(false))}
            </nav>

            <div className="border-t border-slate-100 p-3">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-slate-900">
                    {displayName}
                  </p>
                  <p className="truncate text-[11px] text-slate-500">{user?.email ?? ""}</p>
                </div>
                <button
                  type="button"
                  onClick={() => void logout()}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </button>
              </div>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-sm md:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileOpen(true)}
              className="flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-600 hover:bg-slate-100 md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center">
              <span className="text-[15px] font-semibold tracking-tight text-slate-900">
                {activeNav.label}
              </span>
            </div>
          </div>

          <div className="relative" ref={profileMenuRef}>
            <button
              type="button"
              onClick={() => setProfileMenuOpen((prev) => !prev)}
              aria-expanded={profileMenuOpen}
              aria-haspopup="menu"
              aria-label="Account menu"
              className="flex items-center gap-2 rounded-full border border-slate-200/90 bg-white py-1 pl-1 pr-2.5 text-left transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#14532D] text-[11px] font-semibold text-white">
                {userInitials}
              </span>
              <span className="hidden max-w-[160px] truncate text-[13px] font-medium text-slate-700 sm:inline">
                {displayName}
              </span>
              <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
            </button>

            {profileMenuOpen && (
              <div
                role="menu"
                aria-label="User account options"
                className="absolute right-0 z-30 mt-2 w-56 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
              >
                <div className="border-b border-slate-100 px-2.5 py-2">
                  <p className="truncate text-xs font-semibold text-slate-900">{displayName}</p>
                  <p className="truncate text-[11px] text-slate-500">
                    {user?.store_name || user?.email || ""}
                  </p>
                </div>
                <Link
                  to="/settings"
                  role="menuitem"
                  onClick={() => setProfileMenuOpen(false)}
                  className="mt-1 flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900"
                >
                  <UserIcon className="h-3.5 w-3.5 text-slate-500" />
                  Profile &amp; Settings
                </Link>
                {!impersonating && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileMenuOpen(false);
                      setChangePasswordOpen(true);
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900"
                  >
                    <KeyRound className="h-3.5 w-3.5 text-slate-500" />
                    Change Password
                  </button>
                )}
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    void logout();
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-rose-700 transition-colors hover:bg-rose-50"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-6 md:px-6">
          {impersonating && (
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              <div>
                <span className="font-semibold">Support View (Read-Only):</span>{" "}
                Viewing as <span className="font-semibold">{impersonatedStoreName || user?.store_name || "Shop"}</span>. Changes are disabled.
              </div>
              <button
                type="button"
                onClick={async () => {
                  await authApi.stopImpersonation();
                  await refreshStatus();
                  navigate("/super-admin/shops");
                }}
                className="rounded border border-amber-400 bg-white px-2.5 py-1 text-[11px] font-semibold text-amber-900 hover:bg-amber-100"
              >
                Exit Support View
              </button>
            </div>
          )}
          <Outlet />
        </main>
      </div>

      <ChangePasswordModal
        open={changePasswordOpen}
        onClose={() => setChangePasswordOpen(false)}
      />

      <FirstLoginTelegramModal
        open={showFirstLoginTelegramModal}
        pref={prefQuery.data}
        onDismissed={() => {
          try {
            window.sessionStorage.setItem(telegramSessionKey, "1");
          } catch {
            // Ignore storage errors
          }
          setTelegramModalDismissed(true);
        }}
      />
    </div>
  );
}
