import React, { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ArrowRight, CheckCircle2, Eye, EyeOff, Loader2, Lock } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function RegisterPage() {
  const { authenticated, allowSelfRegistration, refreshStatus } = useAuth();
  const navigate = useNavigate();

  const [storeName, setStoreName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (authenticated) return <Navigate to="/" replace />;

  const hasMinLen = password.length >= 8;
  const hasUpper = /[A-Z]/.test(password);
  const hasLower = /[a-z]/.test(password);
  const hasDigit = /\d/.test(password);
  const strengthScore = [hasMinLen, hasUpper, hasLower, hasDigit].filter(Boolean).length;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (storeName.trim().length < 2) {
      setError("Store name must be at least 2 characters.");
      return;
    }
    if (ownerName.trim().length < 2) {
      setError("Owner name must be at least 2 characters.");
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) {
      setError("Please enter a valid email address.");
      return;
    }
    if (!/^[A-Za-z0-9_.-]{3,32}$/.test(username.trim())) {
      setError("Username must be 3-32 characters (letters, numbers, ., _, -).");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (!hasMinLen || !hasUpper || !hasLower || !hasDigit) {
      setError("Password must be at least 8 characters and include uppercase, lowercase, and a number.");
      return;
    }

    setSubmitting(true);
    try {
      await authApi.register({
        store_name: storeName.trim(),
        owner_name: ownerName.trim(),
        email: email.trim(),
        username: username.trim(),
        password,
        confirm_password: confirmPassword,
      });
      await refreshStatus();
      navigate("/login", {
        replace: true,
        state: {
          registeredMessage: `Account created for ${storeName.trim()}. Sign in to continue.`,
          justRegistered: true,
        },
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create account.");
    } finally {
      setSubmitting(false);
    }
  }

  if (!allowSelfRegistration) {
    return (
      <AuthLayout>
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-600">
            <Lock className="h-5 w-5" />
          </div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Registration Closed
          </h2>
          <p className="text-sm text-slate-500">
            New store self-registration is currently disabled by your workspace administrator.
          </p>
          <Link
            to="/login"
            className="inline-flex h-10 w-full items-center justify-center rounded-lg bg-[#14532D] px-4 text-sm font-medium text-white transition-colors hover:bg-[#114224]"
          >
            Back to Sign In
          </Link>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <div className="mb-5">
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">
          Create KiranaIQ Account
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Set up an isolated procurement workspace for your store.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-3.5" noValidate>
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
          <div className="space-y-1.5">
            <label htmlFor="register-store-name" className="text-sm font-medium text-slate-700">
              Store Name
            </label>
            <Input
              id="register-store-name"
              className="h-10 rounded-lg border-slate-200 bg-white focus-visible:ring-[#14532D]"
              value={storeName}
              onChange={(e) => setStoreName(e.target.value)}
              placeholder="Shree Ganesh Kirana"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-owner-name" className="text-sm font-medium text-slate-700">
              Owner Name
            </label>
            <Input
              id="register-owner-name"
              className="h-10 rounded-lg border-slate-200 bg-white focus-visible:ring-[#14532D]"
              value={ownerName}
              onChange={(e) => setOwnerName(e.target.value)}
              placeholder="Ramesh Kulkarni"
              required
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
          <div className="space-y-1.5">
            <label htmlFor="register-email" className="text-sm font-medium text-slate-700">
              Email Address
            </label>
            <Input
              id="register-email"
              className="h-10 rounded-lg border-slate-200 bg-white focus-visible:ring-[#14532D]"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@store.in"
              autoComplete="email"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-username" className="text-sm font-medium text-slate-700">
              Username
            </label>
            <Input
              id="register-username"
              className="h-10 rounded-lg border-slate-200 bg-white focus-visible:ring-[#14532D]"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="ganesh_kirana"
              autoComplete="username"
              required
            />
          </div>
        </div>

        <div className="space-y-1.5">
          <label htmlFor="register-password" className="text-sm font-medium text-slate-700">
            Password
          </label>
          <div className="relative">
            <Input
              id="register-password"
              className="h-10 rounded-lg border-slate-200 bg-white pr-10 focus-visible:ring-[#14532D]"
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

          {/* Password Strength Indicator */}
          <div className="space-y-1.5 pt-1">
            <div className="grid grid-cols-4 gap-1" aria-hidden="true">
              {[1, 2, 3, 4].map((step) => (
                <span
                  key={step}
                  className={
                    strengthScore >= step
                      ? "h-1 rounded-full bg-[#14532D] transition-colors"
                      : "h-1 rounded-full bg-slate-200 transition-colors"
                  }
                />
              ))}
            </div>
            <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-500">
              <span className={hasMinLen ? "flex items-center gap-1 text-[#14532D]" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> 8+ characters
              </span>
              <span className={hasUpper ? "flex items-center gap-1 text-[#14532D]" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> Uppercase letter
              </span>
              <span className={hasLower ? "flex items-center gap-1 text-[#14532D]" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> Lowercase letter
              </span>
              <span className={hasDigit ? "flex items-center gap-1 text-[#14532D]" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> Number
              </span>
            </div>
          </div>
        </div>

        <div className="space-y-1.5">
          <label htmlFor="register-confirm" className="text-sm font-medium text-slate-700">
            Confirm Password
          </label>
          <Input
            id="register-confirm"
            className="h-10 rounded-lg border-slate-200 bg-white focus-visible:ring-[#14532D]"
            type={showPassword ? "text" : "password"}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            placeholder="Re-enter password"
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
            <>
              Create Account
              <ArrowRight className="ml-2 h-4 w-4" />
            </>
          )}
        </Button>
      </form>

      <p className="mt-5 border-t border-slate-100 pt-5 text-center text-xs text-slate-500">
        Already have an account?{" "}
        <Link to="/login" className="font-semibold text-[#14532D] hover:underline">
          Sign In
        </Link>
      </p>
    </AuthLayout>
  );
}
