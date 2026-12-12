import React, { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Eye, EyeOff, KeyRound, Loader2, Mail, ShieldCheck } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type ResetStep = "email" | "otp" | "password";

export function ForgotPasswordPage() {
  const { loading, authenticated, user, refreshStatus } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState<ResetStep>("email");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [cooldown, setCooldown] = useState(0);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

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

  async function requestOtp(targetEmail: string) {
    const cleanEmail = targetEmail.trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setError("Enter a valid email address.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await authApi.forgotPassword({ email: cleanEmail });
      setEmail(cleanEmail);
      setInfoMessage(res.message);
      setCooldown(Math.max(1, res.cooldown_seconds || 60));
      setStep("otp");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to process password reset request.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleEmailSubmit(e: React.FormEvent) {
    e.preventDefault();
    await requestOtp(email);
  }

  async function handleVerifyOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const cleanOtp = otp.trim();
    if (!/^\d{6}$/.test(cleanOtp)) {
      setError("Enter the 6-digit verification code sent to your email.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await authApi.verifyResetOtp({ email, otp: cleanOtp });
      setResetToken(res.reset_token);
      setInfoMessage("Code verified. Choose a strong new password.");
      setStep("password");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid or expired verification code.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetPassword(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (
      newPassword.length < 8 ||
      !/[A-Z]/.test(newPassword) ||
      !/[a-z]/.test(newPassword) ||
      !/\d/.test(newPassword)
    ) {
      setError(
        "Password must be at least 8 characters and include uppercase, lowercase, and a number.",
      );
      return;
    }

    setSubmitting(true);
    try {
      const res = await authApi.resetPassword({
        email,
        reset_token: resetToken,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      await refreshStatus().catch(() => undefined);
      navigate("/login", {
        replace: true,
        state: { registeredMessage: res.message },
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to reset password.");
    } finally {
      setSubmitting(false);
    }
  }

  const stepIndex = step === "email" ? 1 : step === "otp" ? 2 : 3;

  return (
    <AuthLayout>
      <div className="mb-5">
        <div className="mb-3 flex items-center gap-2 text-xs font-medium text-slate-500">
          <span className="rounded-full bg-[#14532D]/10 px-2.5 py-0.5 text-[#14532D]">
            Step {stepIndex} of 3
          </span>
          <span>Account Recovery</span>
        </div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-900">
          {step === "email" && "Reset your password"}
          {step === "otp" && "Enter verification code"}
          {step === "password" && "Set new password"}
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          {step === "email" && "Enter your registered email to receive a 6-digit verification code."}
          {step === "otp" && "Enter the 6-digit code sent to your email. It expires in 10 minutes."}
          {step === "password" && "Choose a new password. All existing sessions will be signed out."}
        </p>
      </div>

      {infoMessage && (
        <div
          role="status"
          className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-900"
        >
          {infoMessage}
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

      {step === "email" && (
        <form onSubmit={handleEmailSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="forgot-email" className="text-sm font-medium text-slate-700">
              Registered Email
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <Input
                id="forgot-email"
                type="email"
                className="h-10 rounded-lg border-slate-200 bg-white pl-9 transition-colors focus-visible:ring-[#14532D]"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@store.in"
                autoComplete="email"
                required
              />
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
                Sending code...
              </>
            ) : (
              <>
                Send Verification Code
                <ArrowRight className="ml-2 h-4 w-4" />
              </>
            )}
          </Button>
        </form>
      )}

      {step === "otp" && (
        <form onSubmit={handleVerifyOtp} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="forgot-otp" className="text-sm font-medium text-slate-700">
              6-Digit Verification Code
            </label>
            <div className="relative">
              <ShieldCheck className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <Input
                id="forgot-otp"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                className="h-10 rounded-lg border-slate-200 bg-white pl-9 font-mono tracking-[0.3em] transition-colors focus-visible:ring-[#14532D]"
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder="000000"
                autoComplete="one-time-code"
                required
              />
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
                Verifying code...
              </>
            ) : (
              <>
                Verify Code
                <ArrowRight className="ml-2 h-4 w-4" />
              </>
            )}
          </Button>

          <div className="flex items-center justify-between text-xs text-slate-500">
            <button
              type="button"
              onClick={() => {
                setStep("email");
                setOtp("");
                setError(null);
                setInfoMessage(null);
              }}
              className="font-medium text-slate-600 hover:text-slate-900 hover:underline"
            >
              Use a different email
            </button>

            <button
              type="button"
              disabled={cooldown > 0 || submitting}
              onClick={() => void requestOtp(email)}
              className="font-semibold text-[#14532D] hover:underline disabled:cursor-not-allowed disabled:text-slate-400 disabled:no-underline"
            >
              {cooldown > 0 ? `Resend code in ${cooldown}s` : "Resend OTP"}
            </button>
          </div>
        </form>
      )}

      {step === "password" && (
        <form onSubmit={handleResetPassword} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="reset-new-password" className="text-sm font-medium text-slate-700">
              New Password
            </label>
            <div className="relative">
              <KeyRound className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <Input
                id="reset-new-password"
                type={showPassword ? "text" : "password"}
                className="h-10 rounded-lg border-slate-200 bg-white pl-9 pr-10 transition-colors focus-visible:ring-[#14532D]"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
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
            <label htmlFor="reset-confirm-password" className="text-sm font-medium text-slate-700">
              Confirm New Password
            </label>
            <Input
              id="reset-confirm-password"
              type={showPassword ? "text" : "password"}
              className="h-10 rounded-lg border-slate-200 bg-white transition-colors focus-visible:ring-[#14532D]"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your new password"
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
                Resetting password...
              </>
            ) : (
              <>
                Reset Password
                <ArrowRight className="ml-2 h-4 w-4" />
              </>
            )}
          </Button>
        </form>
      )}

      <p className="mt-6 border-t border-slate-100 pt-5 text-center text-xs text-slate-500">
        <Link
          to="/login"
          className="inline-flex items-center gap-1 font-semibold text-[#14532D] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Sign In
        </Link>
      </p>
    </AuthLayout>
  );
}
