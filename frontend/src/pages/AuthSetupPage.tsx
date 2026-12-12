import React, { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Loader2, ShieldCheck } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function AuthSetupPage() {
  const { loading, statusError, needsSetup, authenticated, user, refreshStatus } = useAuth();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
        Checking setup status...
      </div>
    );
  }

  if (authenticated) {
    const target = (user?.role ?? "").toUpperCase() === "SUPER_ADMIN" ? "/super-admin" : "/";
    return <Navigate to={target} replace />;
  }

  if (statusError) {
    return (
      <AuthLayout>
        <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <p className="font-medium">Unable to check setup status</p>
          <p className="mt-1 text-xs">{statusError}</p>
          <Button type="button" size="sm" className="mt-3" onClick={() => void refreshStatus()}>
            Retry
          </Button>
        </div>
      </AuthLayout>
    );
  }

  if (!needsSetup) return <Navigate to="/login" replace />;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await authApi.setupAdmin({
        username,
        email,
        password,
        confirm_password: confirmPassword,
      });
      await refreshStatus();
      navigate("/login", {
        replace: true,
        state: { registeredMessage: "Admin account created. Sign in to continue." },
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to initialize administrator account.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout>
      <div className="mb-6 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D] text-white">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Create Admin Account</h2>
          <p className="text-xs text-slate-500">KiranaIQ V2 · First-Time Store Setup</p>
        </div>
      </div>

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
          <label htmlFor="setup-username" className="text-sm font-medium text-slate-700">
            Username
          </label>
          <Input
            id="setup-username"
            className="h-10 rounded-lg border-slate-200 bg-white transition-colors focus-visible:ring-[#14532D]"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="store_owner"
            autoComplete="username"
            required
          />
        </div>

        <div className="space-y-1.5">
          <label htmlFor="setup-email" className="text-sm font-medium text-slate-700">
            Email
          </label>
          <Input
            id="setup-email"
            className="h-10 rounded-lg border-slate-200 bg-white transition-colors focus-visible:ring-[#14532D]"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="owner@store.in"
            autoComplete="email"
            required
          />
        </div>

        <div className="space-y-1.5">
          <label htmlFor="setup-password" className="text-sm font-medium text-slate-700">
            Password
          </label>
          <div className="relative">
            <Input
              id="setup-password"
              className="h-10 rounded-lg border-slate-200 bg-white pr-10 transition-colors focus-visible:ring-[#14532D]"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Min 8 chars, mixed case + number"
              autoComplete="new-password"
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

        <div className="space-y-1.5">
          <label htmlFor="setup-confirm" className="text-sm font-medium text-slate-700">
            Confirm Password
          </label>
          <Input
            id="setup-confirm"
            className="h-10 rounded-lg border-slate-200 bg-white transition-colors focus-visible:ring-[#14532D]"
            type={showPassword ? "text" : "password"}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            autoComplete="new-password"
            required
          />
        </div>

        <Button
          type="submit"
          className="h-10 w-full rounded-lg bg-[#14532D] font-medium text-white shadow-sm transition-all hover:bg-[#114224]"
          disabled={submitting}
        >
          {submitting ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Creating Account...
            </>
          ) : (
            "Create Account"
          )}
        </Button>
      </form>

      <p className="mt-6 border-t border-slate-100 pt-5 text-center text-xs text-slate-500">
        Already have an account?{" "}
        <Link to="/login" className="font-semibold text-[#14532D] hover:underline">
          Sign In
        </Link>
      </p>
    </AuthLayout>
  );
}
