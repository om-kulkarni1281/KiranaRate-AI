import React, { Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastProvider } from "@/components/ui/toast";
import { AppShell } from "@/components/layout/AppShell";
import { SuperAdminLayout } from "@/components/layout/SuperAdminLayout";
import { AuthSetupPage } from "@/pages/AuthSetupPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { InvoicesPage } from "@/pages/InvoicesPage";
import { InvoiceReviewPage } from "@/pages/InvoiceReviewPage";
import { ProductsPage } from "@/pages/ProductsPage";
import { SuppliersPage } from "@/pages/SuppliersPage";
import { PurchaseLedgerPage } from "@/pages/PurchaseLedgerPage";
import { PriceIntelligencePage } from "@/pages/PriceIntelligencePage";
import { AlertsPage } from "@/pages/AlertsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { SuperAdminAccountsPage } from "@/pages/super-admin/SuperAdminAccountsPage";
import { SuperAdminAuditLogsPage } from "@/pages/super-admin/SuperAdminAuditLogsPage";
import { SuperAdminMonitoringPage } from "@/pages/super-admin/SuperAdminMonitoringPage";
import { SuperAdminOverviewPage } from "@/pages/super-admin/SuperAdminOverviewPage";
import { SuperAdminShopDetailPage } from "@/pages/super-admin/SuperAdminShopDetailPage";
import { SuperAdminShopsPage } from "@/pages/super-admin/SuperAdminShopsPage";

const SuperAdminAnalyticsPage = React.lazy(() =>
  import("@/pages/super-admin/SuperAdminAnalyticsPage").then((m) => ({
    default: m.SuperAdminAnalyticsPage,
  })),
);
const SuperAdminBusinessIntelPage = React.lazy(() =>
  import("@/pages/super-admin/SuperAdminBusinessIntelPage").then((m) => ({
    default: m.SuperAdminBusinessIntelPage,
  })),
);
const SuperAdminSecurityForensicsPage = React.lazy(() =>
  import("@/pages/super-admin/SuperAdminSecurityForensicsPage").then((m) => ({
    default: m.SuperAdminSecurityForensicsPage,
  })),
);
const SuperAdminGovernancePage = React.lazy(() =>
  import("@/pages/super-admin/SuperAdminGovernancePage").then((m) => ({
    default: m.SuperAdminGovernancePage,
  })),
);

function LazyRoute({ children }: { children: React.ReactNode }) {
  return (
    <Suspense
      fallback={
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading module...
        </div>
      }
    >
      {children}
    </Suspense>
  );
}
import { OverviewPreview } from "@/preview/OverviewPreview";
import { InvoicesPreview } from "@/preview/InvoicesPreview";
import { InvoiceReviewPreview } from "@/preview/InvoiceReviewPreview";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function AuthStatusFallback({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-background p-6 text-center">
      <p className="text-sm font-medium text-foreground">Unable to connect to KiranaIQ</p>
      <p className="max-w-md text-xs text-muted-foreground">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="rounded-md bg-[#14532D] px-4 py-2 text-xs font-medium text-white hover:bg-[#114224]"
      >
        Retry
      </button>
    </div>
  );
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { loading, wakingUp, statusError, needsSetup, authenticated, user, refreshStatus } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-1.5 bg-background px-6 text-center text-sm text-muted-foreground">
        <span>{wakingUp ? "Waking up server..." : "Loading workspace..."}</span>
        {wakingUp && (
          <span className="text-xs text-slate-400">
            This may take a few seconds if the server was idle.
          </span>
        )}
      </div>
    );
  }
  if (statusError && !authenticated) {
    return <AuthStatusFallback message={statusError} onRetry={() => void refreshStatus()} />;
  }
  if (needsSetup) return <Navigate to="/setup" replace />;
  if (!authenticated) return <Navigate to="/login" replace />;
  if ((user?.role ?? "").toUpperCase() === "SUPER_ADMIN") {
    return <Navigate to="/super-admin" replace />;
  }
  return <>{children}</>;
}

function SuperAdminRoute({ children }: { children: React.ReactNode }) {
  const { loading, wakingUp, statusError, needsSetup, authenticated, user, refreshStatus } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-1.5 bg-background px-6 text-center text-sm text-muted-foreground">
        <span>{wakingUp ? "Waking up server..." : "Loading admin console..."}</span>
        {wakingUp && (
          <span className="text-xs text-slate-400">
            This may take a few seconds if the server was idle.
          </span>
        )}
      </div>
    );
  }
  if (statusError && !authenticated) {
    return <AuthStatusFallback message={statusError} onRetry={() => void refreshStatus()} />;
  }
  if (needsSetup) return <Navigate to="/setup" replace />;
  if (!authenticated) return <Navigate to="/login" replace />;
  if ((user?.role ?? "").toUpperCase() !== "SUPER_ADMIN") {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/setup" element={<AuthSetupPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/register" element={<RegisterPage />} />

      {/* Phase 2A Visual Previews (isolated sample data) */}
      <Route path="/preview" element={<Navigate to="/preview/overview" replace />} />
      <Route path="/preview/overview" element={<OverviewPreview />} />
      <Route path="/preview/invoices" element={<InvoicesPreview />} />
      <Route path="/preview/review" element={<InvoiceReviewPreview />} />

      {/* Production Application Shell (8 Core Routes) */}
      <Route
        element={
          <ProtectedRoute>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<OverviewPage />} />
        <Route path="/invoices" element={<InvoicesPage />} />
        <Route path="/invoices/:invoiceId" element={<InvoiceReviewPage />} />
        <Route path="/products" element={<ProductsPage />} />
        <Route path="/suppliers" element={<SuppliersPage />} />
        <Route path="/intelligence" element={<PriceIntelligencePage />} />
        <Route path="/ledger" element={<PurchaseLedgerPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>

      {/* Isolated Super Admin Portal */}
      <Route
        path="/super-admin"
        element={
          <SuperAdminRoute>
            <SuperAdminLayout />
          </SuperAdminRoute>
        }
      >
        <Route index element={<SuperAdminOverviewPage />} />
        <Route
          path="analytics"
          element={
            <LazyRoute>
              <SuperAdminAnalyticsPage />
            </LazyRoute>
          }
        />
        <Route
          path="business-intelligence"
          element={
            <LazyRoute>
              <SuperAdminBusinessIntelPage />
            </LazyRoute>
          }
        />
        <Route path="shops" element={<SuperAdminShopsPage />} />
        <Route path="shops/:shopId" element={<SuperAdminShopDetailPage />} />
        <Route path="accounts" element={<SuperAdminAccountsPage />} />
        <Route path="monitoring" element={<SuperAdminMonitoringPage />} />
        <Route
          path="security-forensics"
          element={
            <LazyRoute>
              <SuperAdminSecurityForensicsPage />
            </LazyRoute>
          }
        />
        <Route path="audit-logs" element={<SuperAdminAuditLogsPage />} />
        <Route
          path="governance"
          element={
            <LazyRoute>
              <SuperAdminGovernancePage />
            </LazyRoute>
          }
        />
        <Route
          path="settings"
          element={
            <LazyRoute>
              <SuperAdminGovernancePage />
            </LazyRoute>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <AuthProvider>
            <BrowserRouter>
              <AppRoutes />
            </BrowserRouter>
          </AuthProvider>
        </ToastProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
