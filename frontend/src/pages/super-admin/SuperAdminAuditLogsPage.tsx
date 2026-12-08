import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Search } from "lucide-react";
import { superAdminApi } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { formatShortDate } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";

const PAGE_SIZE = 30;

export function SuperAdminAuditLogsPage() {
  const [search, setSearch] = useState("");
  const [eventType, setEventType] = useState("ALL");
  const [page, setPage] = useState(0);

  const logsQuery = useQuery({
    queryKey: ["super-admin", "audit-logs", eventType, search, page],
    queryFn: () =>
      superAdminApi.listAuditLogs({
        event_type: eventType,
        search: search || undefined,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
  });

  const items = logsQuery.data?.items ?? [];
  const total = logsQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <PageHeader
        title="Platform Audit Logs"
        subtitle="Immutable security and administrative activity trail across KiranaIQ."
      />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => {
                setPage(0);
                setSearch(e.target.value);
              }}
              placeholder="Search event, IP, detail..."
              className="h-9 pl-8 text-xs"
            />
          </div>

          <select
            aria-label="Filter by event type"
            value={eventType}
            onChange={(e) => {
              setPage(0);
              setEventType(e.target.value);
            }}
            className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-xs"
          >
            <option value="ALL">All Events</option>
            <option value="super_admin_login_success">Super Admin Logins</option>
            <option value="super_admin_shop_status_updated">Shop Status Changes</option>
            <option value="super_admin_account_status_updated">Account Status Changes</option>
            <option value="login_success">User Logins</option>
            <option value="login_failed">Failed Logins</option>
            <option value="store_registered">Store Registrations</option>
          </select>

          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={items.length === 0}
            onClick={() =>
              downloadCsv(
                "kiranaiq-audit-logs.csv",
                ["ID", "Timestamp", "Event Type", "Actor", "Shop", "IP", "Details"],
                items.map((row) => [
                  row.id,
                  row.created_at,
                  row.event_type,
                  row.actor_username ?? "",
                  row.shop_name ?? "Platform",
                  row.ip_address ?? "",
                  row.detail_json ?? "",
                ]),
              )
            }
          >
            <Download className="mr-1.5 h-3.5 w-3.5" />
            Export CSV
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Event</th>
                <th className="px-4 py-2.5">Actor</th>
                <th className="px-4 py-2.5">Shop</th>
                <th className="px-4 py-2.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logsQuery.isLoading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    Loading audit logs...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    No audit events found.
                  </td>
                </tr>
              ) : (
                items.map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-50/60">
                    <td className="whitespace-nowrap px-4 py-2.5 text-slate-500">
                      {formatShortDate(ev.created_at)}
                    </td>
                    <td className="px-4 py-2.5 font-mono font-medium text-slate-900">
                      {ev.event_type}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">
                      {ev.actor_username ? `@${ev.actor_username}` : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{ev.shop_name ?? "Platform"}</td>
                    <td className="max-w-xs truncate px-4 py-2.5 font-mono text-[11px] text-slate-500">
                      {ev.detail_json || "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <span>
            Showing {items.length} of {total} events
          </span>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              Previous
            </Button>
            <span>
              Page {page + 1} / {totalPages}
            </span>
            <Button
              size="sm"
              variant="outline"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
