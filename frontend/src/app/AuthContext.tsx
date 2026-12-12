import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { authApi } from "@/lib/api";
import type { AuthStatus, User } from "@/types/auth";

interface AuthContextValue {
  loading: boolean;
  statusError: string | null;
  needsSetup: boolean;
  authenticated: boolean;
  allowSelfRegistration: boolean;
  impersonating: boolean;
  impersonatedStoreName: string | null;
  user: User | null;
  refreshStatus: () => Promise<AuthStatus>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [status, setStatus] = useState<AuthStatus | null>(null);

  const refreshStatus = useCallback(async () => {
    setStatusError(null);
    try {
      const data = await authApi.getStatus();
      setStatus(data);
      setLoading(false);
      return data;
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to reach authentication service.";
      setStatusError(msg);
      setLoading(false);
      throw err;
    }
  }, []);

  useEffect(() => {
    refreshStatus().catch(() => {
      // statusError is stored in context for UI retry handling
    });
  }, [refreshStatus]);

  const logout = useCallback(async () => {
    await authApi.logout();
    await refreshStatus();
  }, [refreshStatus]);

  return (
    <AuthContext.Provider
      value={{
        loading,
        statusError,
        needsSetup: status?.needs_setup ?? false,
        authenticated: status?.authenticated ?? false,
        allowSelfRegistration: status?.allow_self_registration ?? true,
        impersonating: status?.impersonating ?? false,
        impersonatedStoreName: status?.impersonated_store_name ?? null,
        user: status?.user ?? null,
        refreshStatus,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
