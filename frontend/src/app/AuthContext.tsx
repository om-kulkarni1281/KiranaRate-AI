import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, authApi } from "@/lib/api";
import type { AuthStatus, User } from "@/types/auth";

interface AuthContextValue {
  loading: boolean;
  wakingUp: boolean;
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

const COLD_START_RETRY_DELAYS_MS = [1000, 2000];

function isTransientWakeupError(err: unknown): boolean {
  if (err instanceof ApiError) {
    return err.status >= 500 || err.status === 0;
  }
  return true;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [wakingUp, setWakingUp] = useState(false);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [status, setStatus] = useState<AuthStatus | null>(null);

  const refreshStatus = useCallback(async () => {
    setStatusError(null);
    try {
      const data = await authApi.getStatus();
      setStatus(data);
      setWakingUp(false);
      setLoading(false);
      return data;
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to reach authentication service.";
      setStatusError(msg);
      setWakingUp(false);
      setLoading(false);
      throw err;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function bootAuth() {
      for (let attempt = 0; attempt <= COLD_START_RETRY_DELAYS_MS.length; attempt += 1) {
        try {
          const data = await authApi.getStatus();
          if (cancelled) return;
          setStatus(data);
          setStatusError(null);
          setWakingUp(false);
          setLoading(false);
          return;
        } catch (err) {
          if (cancelled) return;
          const canRetry =
            attempt < COLD_START_RETRY_DELAYS_MS.length && isTransientWakeupError(err);
          if (!canRetry) {
            const msg =
              err instanceof Error ? err.message : "Unable to reach authentication service.";
            setStatusError(msg);
            setWakingUp(false);
            setLoading(false);
            return;
          }
          setWakingUp(true);
          await new Promise((resolve) =>
            window.setTimeout(resolve, COLD_START_RETRY_DELAYS_MS[attempt]),
          );
        }
      }
    }
    void bootAuth();
    return () => {
      cancelled = true;
    };
  }, []);

  const logout = useCallback(async () => {
    await authApi.logout();
    await refreshStatus();
  }, [refreshStatus]);

  return (
    <AuthContext.Provider
      value={{
        loading,
        wakingUp,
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
