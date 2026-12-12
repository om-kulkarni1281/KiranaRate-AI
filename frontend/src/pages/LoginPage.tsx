import React, { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function LoginPage() {
  const { loading, statusError, needsSetup, authenticated, allowSelfRegistration, user, refreshStatus } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const registeredMessage =
    (location.state as { registeredMessage?: string } | null)?.registeredMessage ?? null;
  const justRegistered =
    Boolean((location.state as { justRegistered?: boolean } | null)?.justRegistered);

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
        Checking session...
      </div>
    );
  }

  if (authenticated) {
    const target = (user?.role ?? "").toUpperCase() === "SUPER_ADMIN" ? "/super-admin" : "/";
    return <Navigate to={target} replace />;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const authRes = await authApi.login({ identifier, password });
      await refreshStatus();
      const target =
        (authRes.user?.role ?? "").toUpperCase() === "SUPER_ADMIN" ? "/super-admin" : "/";
      navigate(target, {
        replace: true,
        state: justRegistered && target === "/" ? { showTelegramWelcome: true } : undefined,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid username/email or password.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout>
      <div className="mb-6">
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">Welcome back</h2>
        <p className="mt-1 text-sm text-slate-500">
          Sign in to KiranaIQ to manage your store procurement.
        </p>
      </div>

      {statusError && (
        <div
          role="alert"
          className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900"
        >
          <span>{statusError}</span>
          <button
            type="button"
            onClick={() => void refreshStatus()}
            className="shrink-0 font-semibold text-amber-950 underline"
          >
            Retry
          </button>
        </div>
      )}

      {registeredMessage && (
        <div
          role="status"
          className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-900"
        >
          {registeredMessage}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <label htmlFor="login-identifier" className="text-sm font-medium text-slate-700">
            Username or Email
          </label>
          <Input
            id="login-identifier"
            className="h-10 rounded-lg border-slate-200 bg-white transition-colors focus-visible:ring-[#14532D]"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            placeholder="owner@store.in"
            autoComplete="username"
            required
          />
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <label htmlFor="login-password" className="text-sm font-medium text-slate-700">
              Password
            </label>
            <Link
              to="/forgot-password"
              className="text-xs font-medium text-[#14532D] hover:underline"
            >
              Forgot Password?
            </Link>
          </div>
          <div className="relative">
            <Input
              id="login-password"
              className="h-10 rounded-lg border-slate-200 bg-white pr-10 transition-colors focus-visible:ring-[#14532D]"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              autoComplete="current-password"
              required
            />
            <button
              type="button"
              aria-label={showPassword ? "Hide password" : "Show password"}
              onClick={() => setShowPassword((prev) => !prev)}
              className="absolute right-2.5 top-2.5 rounded p-0.5 text-slate-400 transition-colors hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#14532D]"
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </div>

        <Button
          type="submit"
          className="h-10 w-full rounded-lg bg-[#14532D] font-medium text-white shadow-sm transition-all hover:bg-[#114224]"
          disabled={submitting}
        >
          {submitting ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Signing in...
            </>
          ) : (
            <>
              Sign In
              <ArrowRight className="ml-2 h-4 w-4" />
            </>
          )}
        </Button>
      </form>

      {needsSetup ? (
        <p className="mt-6 border-t border-slate-100 pt-5 text-center text-xs text-slate-500">
          First time here?{" "}
          <Link to="/setup" className="font-semibold text-[#14532D] hover:underline">
            Create Admin Account
          </Link>
        </p>
      ) : (
        allowSelfRegistration && (
          <p className="mt-6 border-t border-slate-100 pt-5 text-center text-xs text-slate-500">
            Don&apos;t have an account?{" "}
            <Link to="/register" className="font-semibold text-[#14532D] hover:underline">
              Create Account
            </Link>
          </p>
        )
      )}
    </AuthLayout>
  );
}
