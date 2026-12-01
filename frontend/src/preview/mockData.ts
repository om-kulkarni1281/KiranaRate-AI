export interface PreviewKPI {
  label: string;
  value: string;
  subtext: string;
  delta?: string;
  deltaTone?: "positive" | "neutral" | "warning";
}

export interface SpendPoint {
  day: string;
  spend: number;
  invoices: number;
}

export interface PreviewInvoiceRow {
  id: string;
  invoiceNumber: string;
  source: "WEB" | "TELEGRAM";
  supplierName: string;
  invoiceDate: string;
  lineCount: number;
  totalInr: string;
  status: "PENDING_REVIEW" | "POSTED" | "SCANNING" | "QUEUED" | "SCAN_FAILED" | "REJECTED";
}

export interface PreviewSupplierInsight {
  id: number;
  name: string;
  invoicesCount: number;
  totalSpendInr: string;
  bestRateSharePct: number;
  avgVarianceLabel: string;
  tone: "good" | "neutral" | "warn";
}

export interface PreviewPriceAlert {
  id: number;
  productName: string;
  packSize: string;
  paidRateInr: string;
  cheaperRateInr: string;
  highSupplier: string;
  lowSupplier: string;
  pctDiff: string;
  paidDate: string;
}

export interface PreviewReviewLine {
  id: number;
  lineNumber: number;
  rawDescription: string;
  rawPackSize: string;
  matchedSku: string | null;
  matchedProductLabel: string | null;
  matchConfidence: number | null;
  quantity: string;
  unit: string;
  printedRateInr: string;
  discountInr: string;
  lineTotalInr: string;
  verified: boolean;
  needsAttention?: boolean;
}

export interface PreviewSkuOption {
  sku: string;
  label: string;
}

export const PREVIEW_SKU_CATALOG: PreviewSkuOption[] = [
  { sku: "ASH-ATTA-10KG", label: "Aashirvaad Shudh Chakki Atta (10kg Bag)" },
  { sku: "FRT-SUN-1L", label: "Fortune Sunlite Refined Oil (1L Pouch)" },
  { sku: "PRL-GLD-100G", label: "Parle-G Gold Biscuits (100g Pack)" },
  { sku: "TAT-SLT-1KG", label: "Tata Salt Iodized (1kg Pack)" },
  { sku: "SRF-ESY-1KG", label: "Surf Excel Easy Wash (1kg Pack)" },
  { sku: "RED-TEA-500G", label: "Red Label Natural Care Tea (500g Pack)" },
];

export const OVERVIEW_KPIS: PreviewKPI[] = [
  {
    label: "Total Verified Purchases",
    value: "₹2,84,650",
    subtext: "38 posted invoices in last 30d",
    delta: "+8.4% vs prev 30d",
    deltaTone: "positive",
  },
  {
    label: "Invoices Processed",
    value: "42",
    subtext: "4 awaiting human verification",
    delta: "1 failed scan",
    deltaTone: "neutral",
  },
  {
    label: "Active Suppliers",
    value: "11",
    subtext: "Across 86 tracked store SKUs",
    delta: "92% matched",
    deltaTone: "positive",
  },
  {
    label: "Discovered Savings",
    value: "₹6,420",
    subtext: "3 open supplier rate-gap alerts",
    delta: "Avg 4.8% gap",
    deltaTone: "warning",
  },
];

export const SPEND_TREND_DATA: SpendPoint[] = [
  { day: "Nov 03", spend: 18400, invoices: 3 },
  { day: "Nov 07", spend: 24900, invoices: 4 },
  { day: "Nov 11", spend: 15200, invoices: 2 },
  { day: "Nov 15", spend: 34600, invoices: 5 },
  { day: "Nov 19", spend: 28100, invoices: 4 },
  { day: "Nov 23", spend: 41200, invoices: 6 },
  { day: "Nov 27", spend: 36850, invoices: 5 },
  { day: "Dec 01", spend: 45400, invoices: 6 },
];

export const PREVIEW_INVOICES: PreviewInvoiceRow[] = [
  {
    id: "INV-2026-1042",
    invoiceNumber: "SGA/26-27/4812",
    source: "WEB",
    supplierName: "Shree Ganesh Agencies",
    invoiceDate: "01 Dec 2026",
    lineCount: 6,
    totalInr: "14,820.00",
    status: "PENDING_REVIEW",
  },
  {
    id: "INV-2026-1041",
    invoiceNumber: "MCC-892410",
    source: "WEB",
    supplierName: "Metro Cash & Carry India",
    invoiceDate: "01 Dec 2026",
    lineCount: 11,
    totalInr: "26,450.00",
    status: "PENDING_REVIEW",
  },
  {
    id: "INV-2026-1040",
    invoiceNumber: "PTL/11/904",
    source: "TELEGRAM",
    supplierName: "Patel FMCG Distributors",
    invoiceDate: "30 Nov 2026",
    lineCount: 5,
    totalInr: "9,180.00",
    status: "SCANNING",
  },
  {
    id: "INV-2026-1039",
    invoiceNumber: "BLJ-7721",
    source: "WEB",
    supplierName: "Balaji Wholesale Traders",
    invoiceDate: "30 Nov 2026",
    lineCount: 9,
    totalInr: "18,340.00",
    status: "POSTED",
  },
  {
    id: "INV-2026-1038",
    invoiceNumber: "SGA/26-27/4788",
    source: "WEB",
    supplierName: "Shree Ganesh Agencies",
    invoiceDate: "28 Nov 2026",
    lineCount: 7,
    totalInr: "12,690.00",
    status: "POSTED",
  },
  {
    id: "INV-2026-1037",
    invoiceNumber: "UNREADABLE",
    source: "TELEGRAM",
    supplierName: "Mahalaxmi Grain Mart",
    invoiceDate: "27 Nov 2026",
    lineCount: 0,
    totalInr: "—",
    status: "SCAN_FAILED",
  },
  {
    id: "INV-2026-1036",
    invoiceNumber: "MCC-891004",
    source: "WEB",
    supplierName: "Metro Cash & Carry India",
    invoiceDate: "25 Nov 2026",
    lineCount: 14,
    totalInr: "31,900.00",
    status: "POSTED",
  },
  {
    id: "INV-2026-1035",
    invoiceNumber: "TEST-DUP-02",
    source: "WEB",
    supplierName: "Balaji Wholesale Traders",
    invoiceDate: "24 Nov 2026",
    lineCount: 4,
    totalInr: "4,250.00",
    status: "REJECTED",
  },
];

export const SUPPLIER_INSIGHTS: PreviewSupplierInsight[] = [
  {
    id: 1,
    name: "Shree Ganesh Agencies",
    invoicesCount: 14,
    totalSpendInr: "₹96,400",
    bestRateSharePct: 78,
    avgVarianceLabel: "Lowest on 14 SKUs",
    tone: "good",
  },
  {
    id: 2,
    name: "Metro Cash & Carry India",
    invoicesCount: 9,
    totalSpendInr: "₹84,210",
    bestRateSharePct: 64,
    avgVarianceLabel: "+1.2% vs best",
    tone: "neutral",
  },
  {
    id: 3,
    name: "Patel FMCG Distributors",
    invoicesCount: 8,
    totalSpendInr: "₹58,900",
    bestRateSharePct: 42,
    avgVarianceLabel: "+4.6% on oils/tea",
    tone: "warn",
  },
  {
    id: 4,
    name: "Balaji Wholesale Traders",
    invoicesCount: 7,
    totalSpendInr: "₹45,140",
    bestRateSharePct: 58,
    avgVarianceLabel: "Balanced",
    tone: "neutral",
  },
];

export const PREVIEW_ALERTS: PreviewPriceAlert[] = [
  {
    id: 1,
    productName: "Parle-G Gold Biscuits",
    packSize: "100g Pack",
    paidRateInr: "₹50.00",
    cheaperRateInr: "₹46.00",
    highSupplier: "Patel FMCG Distributors",
    lowSupplier: "Shree Ganesh Agencies",
    pctDiff: "+8.7%",
    paidDate: "30 Nov",
  },
  {
    id: 2,
    productName: "Fortune Sunlite Refined Oil",
    packSize: "1L Pouch",
    paidRateInr: "₹134.50",
    cheaperRateInr: "₹127.00",
    highSupplier: "Balaji Wholesale Traders",
    lowSupplier: "Metro Cash & Carry",
    pctDiff: "+5.9%",
    paidDate: "28 Nov",
  },
  {
    id: 3,
    productName: "Aashirvaad Shudh Chakki Atta",
    packSize: "10kg Bag",
    paidRateInr: "₹418.00",
    cheaperRateInr: "₹402.00",
    highSupplier: "Patel FMCG Distributors",
    lowSupplier: "Shree Ganesh Agencies",
    pctDiff: "+4.0%",
    paidDate: "26 Nov",
  },
];

export const PREVIEW_REVIEW_LINES: PreviewReviewLine[] = [
  {
    id: 1,
    lineNumber: 1,
    rawDescription: "AASHIRVAAD CHAKKI ATTA 10KG BAG",
    rawPackSize: "10kg",
    matchedSku: "ASH-ATTA-10KG",
    matchedProductLabel: "Aashirvaad Shudh Chakki Atta (10kg Bag)",
    matchConfidence: 98,
    quantity: "10",
    unit: "BAG",
    printedRateInr: "405.00",
    discountInr: "30.00",
    lineTotalInr: "4020.00",
    verified: true,
  },
  {
    id: 2,
    lineNumber: 2,
    rawDescription: "FORTUNE SUNLITE REF OIL 1L PCH",
    rawPackSize: "1L",
    matchedSku: "FRT-SUN-1L",
    matchedProductLabel: "Fortune Sunlite Refined Oil (1L Pouch)",
    matchConfidence: 95,
    quantity: "24",
    unit: "POUCH",
    printedRateInr: "129.00",
    discountInr: "48.00",
    lineTotalInr: "3048.00",
    verified: true,
  },
  {
    id: 3,
    lineNumber: 3,
    rawDescription: "PARLE-G GOLD 100GM OUTER",
    rawPackSize: "100g",
    matchedSku: "PRL-GLD-100G",
    matchedProductLabel: "Parle-G Gold Biscuits (100g Pack)",
    matchConfidence: 92,
    quantity: "50",
    unit: "PACK",
    printedRateInr: "46.00",
    discountInr: "0.00",
    lineTotalInr: "2300.00",
    verified: true,
  },
  {
    id: 4,
    lineNumber: 4,
    rawDescription: "TATA SALT IODIZED 1KG PKT",
    rawPackSize: "1kg",
    matchedSku: "TAT-SLT-1KG",
    matchedProductLabel: "Tata Salt Iodized (1kg Pack)",
    matchConfidence: 97,
    quantity: "40",
    unit: "PACK",
    printedRateInr: "24.50",
    discountInr: "0.00",
    lineTotalInr: "980.00",
    verified: true,
  },
  {
    id: 5,
    lineNumber: 5,
    rawDescription: "SURF EXCEL EASY WASH 1KG",
    rawPackSize: "1kg",
    matchedSku: "SRF-ESY-1KG",
    matchedProductLabel: "Surf Excel Easy Wash (1kg Pack)",
    matchConfidence: 89,
    quantity: "20",
    unit: "PACK",
    printedRateInr: "128.00",
    discountInr: "",
    lineTotalInr: "2560.00",
    verified: false,
    needsAttention: true,
  },
  {
    id: 6,
    lineNumber: 6,
    rawDescription: "RED LABEL NATURAL CARE TEA 500G",
    rawPackSize: "500g",
    matchedSku: null,
    matchedProductLabel: null,
    matchConfidence: null,
    quantity: "8",
    unit: "PACK",
    printedRateInr: "239.00",
    discountInr: "0.00",
    lineTotalInr: "1912.00",
    verified: false,
    needsAttention: true,
  },
];
