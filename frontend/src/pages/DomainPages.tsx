import { AlertTriangle } from "lucide-react";
import { DomainTableScaffold } from "@/components/layout/DomainTableScaffold";

export function AlertsPage() {
  return (
    <DomainTableScaffold
      title="Alerts"
      subtitle="Meaningful supplier price differences and Telegram notification delivery logs."
      phaseBadge="Phase 5 Alerts"
      columns={[
        { label: "Product" },
        { label: "Paid Rate", align: "right" },
        { label: "Cheaper Supplier Rate", align: "right" },
        { label: "Difference" },
        { label: "Notification Status" },
        { label: "Status" },
      ]}
      emptyIcon={AlertTriangle}
      emptyTitle="No price-gap alerts generated"
      emptyDescription="Automated price-gap detection and Telegram alert notifications activate in Phase 5."
    />
  );
}
