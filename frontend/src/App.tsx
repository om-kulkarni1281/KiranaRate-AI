import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import { AuthSetupPage } from "@/pages/AuthSetupPage";
import { LoginPage } from "@/pages/LoginPage";
import { FoundationStatusPage } from "@/pages/FoundationStatusPage";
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
      <Route path="/preview" element={<Navigate to="/preview/overview" replace />} />
      <Route path="/preview/overview" element={<OverviewPreview />} />
      <Route path="/preview/invoices" element={<InvoicesPreview />} />
      <Route path="/preview/review" element={<InvoiceReviewPreview />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <FoundationStatusPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
