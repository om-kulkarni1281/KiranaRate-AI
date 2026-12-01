import {
  AlertTriangle,
  BookOpen,
  Building2,
  FileText,
  LineChart,
  Package,
} from "lucide-react";
import { DomainTableScaffold } from "@/components/layout/DomainTableScaffold";

export function InvoicesPage() {
  return (
    <DomainTableScaffold
      title="Invoices"
      subtitle="Upload wholesale bills, monitor AI extraction, and review before posting to ledger."
      phaseBadge="Phase 3 Pipeline"
      columns={[
        { label: "Invoice Ref" },
        { label: "Supplier" },
        { label: "Invoice Date" },
        { label: "Source" },
        { label: "Line Items", align: "right" },
        { label: "Total (INR)", align: "right" },
        { label: "Status" },
      ]}
      emptyIcon={FileText}
      emptyTitle="No invoices in workspace"
      emptyDescription="Invoice upload, Gemini extraction, and the two-panel human verification workflow connect here in Phase 3."
    />
  );
}

export function ProductsPage() {
  return (
    <DomainTableScaffold
      title="Products"
      subtitle="Canonical store SKU catalog with normalized pack sizes and unit keys."
      phaseBadge="Phase 4 Catalog"
      columns={[
        { label: "SKU Code" },
        { label: "Product Name" },
        { label: "Brand" },
        { label: "Pack Size" },
        { label: "Canonical Unit" },
        { label: "Status" },
      ]}
      emptyIcon={Package}
      emptyTitle="No canonical products added"
      emptyDescription="Product SKU management and pack-size unit normalization activate in Phase 4."
    />
  );
}

export function SuppliersPage() {
  return (
    <DomainTableScaffold
      title="Suppliers"
      subtitle="Distributor directory tracking verified spend, GSTIN, and invoice volume."
      phaseBadge="Phase 4 Directory"
      columns={[
        { label: "Supplier Name" },
        { label: "Phone" },
        { label: "GSTIN" },
        { label: "Verified Bills", align: "right" },
        { label: "Total Spend (INR)", align: "right" },
        { label: "Status" },
      ]}
      emptyIcon={Building2}
      emptyTitle="No suppliers recorded"
      emptyDescription="Confirmed distributor profiles and spend summaries activate in Phase 4."
    />
  );
}

export function PriceIntelligencePage() {
  return (
    <DomainTableScaffold
      title="Price Intelligence"
      subtitle="Compare identical SKUs across suppliers using verified historical unit prices."
      phaseBadge="Phase 4 Analytics"
      columns={[
        { label: "Product & Pack" },
        { label: "Lowest Supplier" },
        { label: "Lowest Unit Rate", align: "right" },
        { label: "Highest Unit Rate", align: "right" },
        { label: "Variance", align: "right" },
        { label: "Last Purchase" },
      ]}
      emptyIcon={LineChart}
      emptyTitle="No price comparisons available"
      emptyDescription="Unit-safe supplier rate comparisons and price trend charts activate once purchases are recorded in Phase 4."
    />
  );
}

export function PurchaseLedgerPage() {
  return (
    <DomainTableScaffold
      title="Purchase Ledger"
      subtitle="Audit-grade record of verified, human-approved purchases in integer paise precision."
      phaseBadge="Phase 4 Ledger"
      columns={[
        { label: "Purchase Date" },
        { label: "Invoice Ref" },
        { label: "Supplier" },
        { label: "SKU / Product" },
        { label: "Quantity", align: "right" },
        { label: "Net Amount", align: "right" },
        { label: "Normalized Rate", align: "right" },
      ]}
      emptyIcon={BookOpen}
      emptyTitle="Purchase ledger is empty"
      emptyDescription="Only human-verified and approved invoice line items enter the ledger starting in Phases 3 and 4."
    />
  );
}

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
