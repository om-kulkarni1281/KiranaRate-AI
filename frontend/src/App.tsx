import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastProvider } from "@/components/ui/toast";
import { AppShell } from "@/components/layout/AppShell";
import { AuthSetupPage } from "@/pages/AuthSetupPage";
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

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { loading, needsSetup, authenticated } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
        Loading workspace...
      </div>
    );
  }
  if (needsSetup) return <Navigate to="/setup" replace />;
  if (!authenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/setup" element={<AuthSetupPage />} />
      <Route path="/login" element={<LoginPage />} />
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
