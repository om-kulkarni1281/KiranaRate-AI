import React, { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Store, Eye, EyeOff, CheckCircle2 } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function RegisterPage() {
  const { authenticated, refreshStatus } = useAuth();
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
        },
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create account.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-md rounded-lg border bg-card p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Store className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Create KiranaIQ Account</h1>
            <p className="text-xs text-muted-foreground">Set up your store workspace</p>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5" noValidate>
          <div className="space-y-1.5">
            <label htmlFor="register-store-name" className="text-sm font-medium">
              Store Name
            </label>
            <Input
              id="register-store-name"
              value={storeName}
              onChange={(e) => setStoreName(e.target.value)}
              placeholder="Shree Ganesh Kirana"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-owner-name" className="text-sm font-medium">
              Owner Name
            </label>
            <Input
              id="register-owner-name"
              value={ownerName}
              onChange={(e) => setOwnerName(e.target.value)}
              placeholder="Ramesh Kulkarni"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-email" className="text-sm font-medium">
              Email Address
            </label>
            <Input
              id="register-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@store.in"
              autoComplete="email"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-username" className="text-sm font-medium">
              Username
            </label>
            <Input
              id="register-username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="ganesh_kirana"
              autoComplete="username"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-password" className="text-sm font-medium">
              Password
            </label>
            <div className="relative">
              <Input
                id="register-password"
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
                className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-foreground"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            <div className="grid grid-cols-2 gap-1 pt-1 text-[11px] text-muted-foreground">
              <span className={hasMinLen ? "flex items-center gap-1 text-primary" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> 8+ characters
              </span>
              <span className={hasUpper ? "flex items-center gap-1 text-primary" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> Uppercase letter
              </span>
              <span className={hasLower ? "flex items-center gap-1 text-primary" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> Lowercase letter
              </span>
              <span className={hasDigit ? "flex items-center gap-1 text-primary" : "flex items-center gap-1"}>
                <CheckCircle2 className="h-3 w-3" /> Number
              </span>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="register-confirm" className="text-sm font-medium">
              Confirm Password
            </label>
            <Input
              id="register-confirm"
              type={showPassword ? "text" : "password"}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              autoComplete="new-password"
              required
            />
          </div>

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? "Creating Account..." : "Create Account"}
          </Button>
        </form>

        <p className="mt-5 text-center text-xs text-muted-foreground">
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Sign In
          </Link>
        </p>
      </div>
    </div>
  );
}
