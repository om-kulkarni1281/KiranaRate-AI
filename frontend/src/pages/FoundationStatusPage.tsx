import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, LogOut } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";

export function FoundationStatusPage() {
  const { user, logout } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: authApi.getHealth,
  });

  return (
    <div className="min-h-screen bg-background p-8">
      <div className="mx-auto max-w-3xl space-y-6">
        <header className="flex items-center justify-between rounded-lg border bg-card px-6 py-4">
          <div>
            <h1 className="text-base font-semibold">KiranaIQ V2 · Foundation Ready</h1>
            <p className="text-sm text-muted-foreground">
              Signed in as <span className="font-medium text-foreground">{user?.username}</span> ({user?.email})
            </p>
          </div>
          <Button variant="outline" onClick={() => void logout()}>
            <LogOut className="h-4 w-4" />
            Sign Out
          </Button>
        </header>

        <section className="rounded-lg border bg-card p-6">
          <div className="mb-4 flex items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-primary" />
            <h2 className="text-sm font-semibold">Backend Connectivity & Environment Status</h2>
          </div>

          {healthQuery.isLoading && (
            <p className="text-sm text-muted-foreground">Checking FastAPI & SQLite status...</p>
          )}
          {healthQuery.isError && (
            <p className="text-sm text-destructive">Failed to reach backend health endpoint.</p>
          )}
          {healthQuery.data && (
            <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div>
                <dt className="text-muted-foreground">API Status</dt>
                <dd className="font-mono font-medium uppercase text-primary">{healthQuery.data.status}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Database</dt>
                <dd className="font-mono font-medium">{healthQuery.data.database}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">AI Provider</dt>
                <dd className="font-mono font-medium">{healthQuery.data.ai_provider}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Notifications</dt>
                <dd className="font-mono font-medium">{healthQuery.data.notification_provider}</dd>
              </div>
            </dl>
          )}
        </section>
      </div>
    </div>
  );
}
