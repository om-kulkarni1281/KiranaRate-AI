import { useQuery } from "@tanstack/react-query";
import { LogOut, Server, ShieldCheck } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { authApi } from "@/lib/api";
import { formatShortDate } from "@/lib/format";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";

export function SettingsPage() {
  const { user, logout } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: authApi.getHealth,
  });

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle="Store administrator profile, session security, and connected runtime status."
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>Administrator Account</CardTitle>
                <CardDescription>Single-store authenticated owner profile</CardDescription>
              </div>
            </div>
            <StatusBadge tone="success" withDot>
              {user?.role ?? "ADMIN"}
            </StatusBadge>
          </CardHeader>
          <CardContent className="space-y-4">
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-slate-500">Username</dt>
                <dd className="mt-0.5 font-medium text-slate-900">{user?.username ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Email</dt>
                <dd className="mt-0.5 font-medium text-slate-900">{user?.email ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Account Created</dt>
                <dd className="mt-0.5 font-mono text-xs text-slate-700">
                  {formatShortDate(user?.created_at)}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Session Protection</dt>
                <dd className="mt-0.5 text-xs text-slate-700">HTTP-Only Cookie + CSRF</dd>
              </div>
            </dl>

            <div className="border-t border-slate-100 pt-4">
              <Button variant="outline" onClick={() => void logout()}>
                <LogOut className="h-4 w-4" />
                Sign Out of Workspace
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-[#14532D]" />
              <div>
                <CardTitle>System &amp; Provider Health</CardTitle>
                <CardDescription>Live backend connectivity &amp; active adapters</CardDescription>
              </div>
            </div>
            {healthQuery.data && (
              <StatusBadge tone={healthQuery.data.status === "ok" ? "success" : "danger"} withDot>
                {healthQuery.data.status.toUpperCase()}
              </StatusBadge>
            )}
          </CardHeader>
          <CardContent>
            {healthQuery.isLoading && (
              <p className="text-sm text-slate-500">Checking backend status...</p>
            )}
            {healthQuery.isError && (
              <p className="text-sm text-rose-700">Unable to reach backend `/health` endpoint.</p>
            )}
            {healthQuery.data && (
              <dl className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-xs text-slate-500">Environment</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.environment}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">SQLite Database</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.database}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">AI Extraction Provider</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.ai_provider}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Notification Provider</dt>
                  <dd className="mt-0.5 font-mono text-xs font-medium text-slate-900">
                    {healthQuery.data.notification_provider}
                  </dd>
                </div>
              </dl>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
