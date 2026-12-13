import { useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Briefcase,
  ChevronDown,
  FileSearch,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings2,
  Shield,
  ShieldAlert,
  SlidersHorizontal,
  Store,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { ChangePasswordModal } from "@/components/auth/ChangePasswordModal";
import { superAdminApi } from "@/lib/api";
import { cn } from "@/lib/utils";

const ADMIN_NAV = [
  { to: "/super-admin", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/super-admin/analytics", label: "Analytics", icon: BarChart3, end: false },
  { to: "/super-admin/business-intelligence", label: "Business Intel", icon: Briefcase, end: false },
  { to: "/super-admin/shops", label: "Shops", icon: Store, end: false },
  { to: "/super-admin/accounts", label: "Accounts", icon: Users, end: false },
  { to: "/super-admin/monitoring", label: "Observability", icon: Activity, end: false },
  { to: "/super-admin/security-forensics", label: "Security Forensics", icon: ShieldAlert, end: false },
  { to: "/super-admin/audit-logs", label: "Audit Logs", icon: FileSearch, end: false },
  { to: "/super-admin/governance", label: "Governance", icon: SlidersHorizontal, end: false },
  { to: "/super-admin/settings", label: "Settings", icon: Settings2, end: false },
];

function getUserInitials(name?: string | null, username?: string | null): string {
  const source = (name || username || "SA").trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

function formatRoleLabel(role?: string | null): string {
  if (!role) return "Super Admin";
  if (role.toUpperCase() === "SUPER_ADMIN") return "Super Admin";
  return role
    .toLowerCase()
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

const SA_SIDEBAR_STORAGE_KEY = "kiranaiq_sa_sidebar_collapsed";

function getInitialCollapsedState(): boolean {
  try {
    const saved = window.localStorage.getItem(SA_SIDEBAR_STORAGE_KEY);
    if (saved !== null) return saved === "true";
    return window.innerWidth >= 768 && window.innerWidth < 1024;
  } catch {
    return false;
  }
}

export function SuperAdminLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState<boolean>(getInitialCollapsedState);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [changePasswordOpen, setChangePasswordOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setPaletteOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const shopSearchQuery = useQuery({
    queryKey: ["super-admin", "palette-shops", paletteQuery],
    queryFn: () => superAdminApi.listShops({ search: paletteQuery.trim(), limit: 6 }),
    enabled: paletteOpen && paletteQuery.trim().length >= 2,
  });

  useEffect(() => {
    try {
      window.localStorage.setItem(SA_SIDEBAR_STORAGE_KEY, String(collapsed));
    } catch {
      // Ignore storage errors
    }
  }, [collapsed]);

  const displayName = user?.owner_name?.trim() || user?.username || "Super Admin";
  const userInitials = useMemo(
    () => getUserInitials(user?.owner_name, user?.username),
    [user?.owner_name, user?.username],
  );

  const activeSection = useMemo(() => {
    const match = ADMIN_NAV.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to),
    );
    return match?.label ?? "Super Admin";
  }, [location.pathname]);

  useEffect(() => {
    setMobileOpen(false);
    setProfileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!profileMenuOpen) return;
    function handleOutsideClick(e: MouseEvent) {
      if (profileMenuRef.current && !profileMenuRef.current.contains(e.target as Node)) {
        setProfileMenuOpen(false);
      }
    }
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setProfileMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [profileMenuOpen]);

  useEffect(() => {
    if (!mobileOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [mobileOpen]);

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

  function renderNavContent(isCompact: boolean, isMobile = false) {
    return (
      <div className="flex h-full flex-col border-r border-slate-200 bg-white text-slate-900">
        <div
          className={cn(
            "flex h-14 items-center border-b border-slate-100 px-4",
            isCompact ? "justify-center px-2" : "justify-between",
          )}
        >
          <Link
            to="/super-admin"
            onClick={() => setMobileOpen(false)}
            className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#14532D] text-white">
              <Shield className="h-4 w-4" />
            </div>
            {!isCompact && (
              <div>
                <div className="text-[14px] font-semibold tracking-tight text-slate-900">KiranaIQ</div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#14532D]">
                  Platform Admin
                </div>
              </div>
            )}
          </Link>
          {isMobile && (
            <button
              type="button"
              className="rounded-md p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 md:hidden"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-3" aria-label="Super Admin navigation">
          {ADMIN_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all duration-200 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]/70 focus-visible:ring-offset-1",
                    isActive
                      ? "bg-[#F0FDF4] font-semibold text-[#14532D] shadow-xs ring-1 ring-[#14532D]/15"
                      : cn(
                          "text-slate-600 hover:bg-slate-100/90 hover:text-slate-900 hover:shadow-[0_2px_8px_-2px_rgba(15,23,42,0.08)]",
                          isCompact ? "hover:scale-[1.04]" : "hover:translate-x-1",
                        ),
                    isCompact && "justify-center px-0",
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0 transition-transform duration-200 ease-out",
                        isActive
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
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-100 p-3">
          {isCompact ? (
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign Out"
              aria-label="Sign Out"
              className="mx-auto flex h-8 w-8 items-center justify-center rounded-md text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
            >
              <LogOut className="h-4 w-4" />
            </button>
          ) : (
            <div className="flex items-center gap-2.5 rounded-md px-1.5 py-1.5">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#F0FDF4] text-xs font-semibold text-[#14532D]">
                {userInitials}
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-medium text-slate-900">{displayName}</div>
                <div className="truncate text-[11px] text-slate-500">{user?.email}</div>
              </div>
              <button
                type="button"
                onClick={() => void logout()}
                title="Sign Out"
                aria-label="Sign Out"
                className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 transition-[width] duration-200 md:block",
          collapsed ? "w-16" : "w-60",
        )}
      >
        {renderNavContent(collapsed)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-modal="true">
          <div className="relative z-10 w-64 shrink-0 shadow-xl">{renderNavContent(false, true)}</div>
          <div
            className="fixed inset-0 bg-slate-900/35 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-sm md:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-600 hover:bg-slate-100 md:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setCollapsed((prev) => !prev)}
              className="hidden h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D] md:flex"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"}
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </button>
            <span className="text-[15px] font-semibold tracking-tight text-slate-900">
              {activeSection}
            </span>
            <span className="hidden rounded-full border border-[#14532D]/20 bg-[#F0FDF4] px-2.5 py-0.5 text-[11px] font-semibold text-[#14532D] sm:inline-flex">
              Super Admin Console
            </span>
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="hidden items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100 md:inline-flex"
            >
              <Search className="h-3 w-3" />
              Quick Jump (Ctrl+K)
            </button>
          </div>

          <div className="relative" ref={profileMenuRef}>
            <button
              type="button"
              onClick={() => setProfileMenuOpen((prev) => !prev)}
              aria-expanded={profileMenuOpen}
              aria-haspopup="menu"
              aria-label="Profile menu"
              className="flex items-center gap-2 rounded-full border border-slate-200/90 bg-white py-1 pl-1 pr-2.5 text-left transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#14532D] text-[11px] font-semibold text-white">
                {userInitials}
              </span>
              <span className="hidden max-w-[160px] truncate text-[13px] font-medium text-slate-700 sm:inline">
                {displayName}
              </span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 text-slate-400 transition-transform duration-150",
                  profileMenuOpen && "rotate-180",
                )}
              />
            </button>

            {profileMenuOpen && (
              <div
                role="menu"
                aria-label="Super Admin profile options"
                className="absolute right-0 z-30 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
              >
                <div className="border-b border-slate-100 px-2.5 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-xs font-semibold text-slate-900">{displayName}</p>
                    <span className="shrink-0 rounded bg-[#F0FDF4] px-1.5 py-0.5 text-[10px] font-semibold text-[#14532D]">
                      {formatRoleLabel(user?.role)}
                    </span>
                  </div>
                  <p className="mt-0.5 truncate text-[11px] text-slate-500">{user?.email ?? ""}</p>
                </div>

                <Link
                  to="/super-admin/settings"
                  role="menuitem"
                  onClick={() => setProfileMenuOpen(false)}
                  className="mt-1 flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
                >
                  <Settings2 className="h-3.5 w-3.5 text-slate-500" />
                  Platform Settings
                </Link>

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    setChangePasswordOpen(true);
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
                >
                  <KeyRound className="h-3.5 w-3.5 text-slate-500" />
                  Change Password
                </button>

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    void logout();
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-rose-700 transition-colors hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-6 md:px-6">
          <Outlet />
        </main>
      </div>

      {paletteOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Super Admin Quick Jump"
          className="fixed inset-0 z-50 flex items-start justify-center bg-slate-900/40 pt-20 px-4"
          onClick={() => setPaletteOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center border-b border-slate-200 px-3">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                autoFocus
                value={paletteQuery}
                onChange={(e) => setPaletteQuery(e.target.value)}
                placeholder="Jump to Super Admin module or search shop..."
                className="h-11 w-full bg-transparent px-2.5 text-xs text-slate-900 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setPaletteOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-72 overflow-y-auto p-2 space-y-1 text-xs">
              {(() => {
                const descriptions: Record<string, string> = {
                  "/super-admin": "Platform summary",
                  "/super-admin/analytics": "Usage & growth metrics",
                  "/super-admin/business-intelligence": "Product & supplier insights",
                  "/super-admin/shops": "Registered stores & quotas",
                  "/super-admin/accounts": "Users & access control",
                  "/super-admin/monitoring": "Health, backups & Telegram",
                  "/super-admin/security-forensics": "Lockouts & security events",
                  "/super-admin/audit-logs": "Activity & compliance trail",
                  "/super-admin/governance": "Maintenance, alerts & billing",
                  "/super-admin/settings": "Platform configuration",
                };
                const filteredNav = ADMIN_NAV.filter((n) =>
                  n.label.toLowerCase().includes(paletteQuery.trim().toLowerCase()),
                );
                const matchingShops = shopSearchQuery.data?.items ?? [];
                if (filteredNav.length === 0 && matchingShops.length === 0) {
                  return (
                    <div className="px-3 py-6 text-center text-slate-500">
                      No matching pages or shops.
                    </div>
                  );
                }
                return (
                  <>
                    {filteredNav.map((item) => {
                      const Icon = item.icon;
                      return (
                        <button
                          key={item.to}
                          type="button"
                          onClick={() => {
                            setPaletteOpen(false);
                            setPaletteQuery("");
                            navigate(item.to);
                          }}
                          className="flex w-full items-center justify-between rounded-md px-3 py-2 text-left font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <span className="flex items-center gap-2.5">
                            <Icon className="h-3.5 w-3.5 text-slate-500" />
                            <span>{item.label}</span>
                          </span>
                          <span className="text-[11px] font-normal text-slate-400">
                            {descriptions[item.to] ?? "Open section"}
                          </span>
                        </button>
                      );
                    })}
                    {matchingShops.length > 0 && (
                      <div className="border-t border-slate-100 pt-1.5 mt-1.5">
                        <div className="px-3 py-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                          Matching Shops
                        </div>
                        {matchingShops.map((shop) => (
                          <button
                            key={shop.id}
                            type="button"
                            onClick={() => {
                              setPaletteOpen(false);
                              setPaletteQuery("");
                              navigate(`/super-admin/shops/${shop.id}`);
                            }}
                            className="flex w-full items-center justify-between rounded-md px-3 py-2 text-left hover:bg-slate-100"
                          >
                            <span className="flex items-center gap-2.5">
                              <Store className="h-3.5 w-3.5 text-slate-500" />
                              <span className="font-medium text-slate-900">{shop.name}</span>
                            </span>
                            <span className="text-[11px] text-slate-500">{shop.owner_name}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </>
                );
              })()}
            </div>
          </div>
        </div>
      )}

      <ChangePasswordModal
        open={changePasswordOpen}
        onClose={() => setChangePasswordOpen(false)}
      />
    </div>
  );
}
