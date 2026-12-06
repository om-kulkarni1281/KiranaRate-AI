import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Briefcase,
  FileSearch,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings2,
  Shield,
  ShieldAlert,
  SlidersHorizontal,
  Store,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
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

export function SuperAdminLayout() {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col bg-slate-950 text-slate-200">
      <div className="flex h-14 items-center justify-between border-b border-slate-800 px-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-600 text-white">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <div className="text-[13px] font-semibold tracking-tight text-white">KiranaIQ</div>
            <div className="text-[10px] font-medium uppercase tracking-wider text-emerald-400">
              Platform Admin
            </div>
          </div>
        </div>
        <button
          type="button"
          className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white md:hidden"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Super Admin navigation">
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
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] font-medium transition-colors",
                  isActive
                    ? "bg-emerald-600/20 text-emerald-300"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-100",
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-slate-800 p-3">
        <div className="mb-2 px-2">
          <div className="truncate text-xs font-medium text-white">
            {user?.owner_name || user?.username}
          </div>
          <div className="truncate text-[11px] text-slate-400">{user?.email}</div>
        </div>
        <button
          type="button"
          onClick={() => void logout()}
          className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-900 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 md:block">{navContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="w-64 shrink-0">{navContent}</div>
          <div
            className="flex-1 bg-slate-900/60"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-[#14532D]">
              Super Admin Console
            </span>
          </div>
          <div className="text-xs text-slate-500">
            Signed in as <span className="font-medium text-slate-800">{user?.username}</span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
