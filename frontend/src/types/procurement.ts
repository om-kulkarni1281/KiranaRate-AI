export interface ProductManage {
  id: number;
  sku_code: string;
  name: string;
  brand: string | null;
  category: string | null;
  pack_size_label: string;
  pack_value: string;
  pack_unit: string;
  canonical_unit_key: string;
  is_active: boolean;
  purchase_count: number;
  latest_unit_price_paise: number | null;
  mapped_raw_descriptions: string[];
  created_at: string;
  updated_at: string;
}

export interface UnmappedRawLine {
  line_id: number;
  invoice_id: number;
  invoice_uid: string;
  invoice_number: string | null;
  raw_product_name: string;
  raw_pack_size: string | null;
  raw_quantity: string | null;
  raw_unit: string | null;
}

export interface SupplierManage {
  id: number;
  name: string;
  normalized_name: string;
  phone: string | null;
  gstin: string | null;
  credit_days?: number;
  is_active: boolean;
  verified_invoices_count: number;
  verified_purchases_count: number;
  total_spend_paise: number;
  outstanding_paise?: number;
  last_purchase_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface PurchaseLedgerItem {
  id: number;
  invoice_id: number;
  invoice_uid: string;
  invoice_number: string | null;
  product_id: number;
  product_sku: string;
  product_name: string;
  pack_size_label: string;
  supplier_id: number;
  supplier_name: string;
  purchase_date: string;
  quantity: string;
  unit: string;
  normalized_quantity: string;
  net_amount_paise: number;
  normalized_unit_price_paise: number;
  canonical_unit_key: string;
  standard_base_rate_paise: number | null;
  standard_base_unit_label: string | null;
  is_comparable: boolean;
  exclusion_reason: string | null;
  created_at: string;
}

export interface SupplierDetail extends SupplierManage {
  recent_invoices: {
    id: number;
    invoice_uid: string;
    invoice_number: string | null;
    invoice_date: string | null;
    total_paise: number | null;
    status: string;
  }[];
  recent_purchases: PurchaseLedgerItem[];
}

export interface PurchaseLedgerListResponse {
  items: PurchaseLedgerItem[];
  total: number;
  total_net_amount_paise: number;
}

export interface SupplierRateSummary {
  supplier_id: number;
  supplier_name: string;
  latest_rate_paise: number;
  best_rate_paise: number;
  average_rate_paise: number;
  purchase_count: number;
  last_purchase_date: string;
  total_normalized_quantity: string;
}

export interface PriceTrendPoint {
  purchase_date: string;
  supplier_id: number;
  supplier_name: string;
  unit_price_paise: number;
  invoice_number: string | null;
}

export interface ExcludedPurchaseInfo {
  purchase_id: number;
  invoice_uid: string;
  supplier_name: string;
  purchase_date: string;
  raw_quantity: string;
  raw_unit: string;
  reason: string;
}

export interface ProductPriceComparisonSummary {
  product_id: number;
  sku_code: string;
  product_name: string;
  brand: string | null;
  category: string | null;
  pack_size_label: string;
  canonical_unit_key: string;
  standard_base_unit_label: string | null;
  supplier_count: number;
  purchase_count: number;
  excluded_count: number;
  latest_rate_paise: number;
  latest_supplier_name: string;
  latest_purchase_date: string;
  best_historical_rate_paise: number;
  best_supplier_name: string;
  best_purchase_date: string;
  best_standard_base_rate_paise: number | null;
  highest_historical_rate_paise: number;
  highest_supplier_name: string;
  average_historical_rate_paise: number;
  price_diff_paise: number;
  pct_diff: string;
  is_meaningful_gap: boolean;
}

export interface ProductPriceComparisonListResponse {
  items: ProductPriceComparisonSummary[];
  lookback_days: number;
  min_gap_pct: number;
  total_excluded_records: number;
  disclaimer: string;
}

export interface ProductPriceIntelligenceDetail {
  summary: ProductPriceComparisonSummary;
  suppliers: SupplierRateSummary[];
  trend: PriceTrendPoint[];
  excluded_purchases: ExcludedPurchaseInfo[];
  disclaimer: string;
}

export interface DashboardOverview {
  lookback_days: number;
  total_verified_purchases_paise: number;
  total_verified_purchases_count: number;
  total_invoices_processed: number;
  pending_review_invoices: number;
  posted_invoices_count: number;
  active_suppliers_count: number;
  tracked_products_count: number;
  spend_trend: { date: string; spend_paise: number; purchase_count: number }[];
  supplier_insights: {
    supplier_id: number;
    supplier_name: string;
    verified_invoices_count: number;
    total_spend_paise: number;
    best_rate_wins: number;
    compared_products_count: number;
  }[];
  meaningful_price_differences: {
    product_id: number;
    product_name: string;
    pack_size_label: string;
    high_supplier_name: string;
    low_supplier_name: string;
    high_rate_paise: number;
    low_rate_paise: number;
    price_diff_paise: number;
    pct_diff: string;
    latest_purchase_date: string;
  }[];
  disclaimer: string;
}

export interface SupplierPurchaseOrderItem {
  product_id: number;
  sku_code: string;
  product_name: string;
  pack_size_label: string;
  suggested_qty: number;
  unit_rate_paise: number;
  line_total_paise: number;
}

export interface SupplierPurchaseOrder {
  supplier_id: number | null;
  supplier_name: string;
  supplier_phone: string | null;
  supplier_gstin: string | null;
  credit_days: number;
  items: SupplierPurchaseOrderItem[];
  estimated_total_paise: number;
  whatsapp_text: string;
}

export interface SupplierPurchaseOrdersResponse {
  lookback_days: number;
  total_orders: number;
  orders: SupplierPurchaseOrder[];
}
