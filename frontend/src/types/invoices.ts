export type InvoiceStatus =
  | "QUEUED"
  | "SCANNING"
  | "PENDING_REVIEW"
  | "APPROVED"
  | "POSTED"
  | "REJECTED"
  | "SCAN_FAILED";

export type SkuMatchStatus = "EXISTING_MATCH" | "NEW_SKU_SUGGESTED" | "NEEDS_CLARIFICATION";

export interface ProposedSku {
  name: string;
  brand: string | null;
  sku_code: string;
  pack_size_label: string;
  pack_value: string;
  pack_unit: string;
}

export interface InvoiceLine {
  id: number;
  line_number: number;
  raw_product_name: string;
  raw_brand: string | null;
  raw_pack_size: string | null;
  raw_quantity: string | null;
  raw_unit: string | null;
  raw_rate_paise: number | null;
  raw_discount_paise: number | null;
  raw_line_total_paise: number | null;
  product_id: number | null;
  product_sku: string | null;
  product_name: string | null;
  product_canonical_unit_key: string | null;
  suggested_match_confidence: number | null;
  verified_quantity: string | null;
  verified_unit: string | null;
  verified_line_total_paise: number | null;
  is_verified: boolean;
  historical_avg_rate_paise: number | null;
  rate_hike_pct: number | null;
  rate_hike_flag: boolean;
  match_status?: SkuMatchStatus;
  proposed_sku?: ProposedSku | null;
}

export interface InvoiceSummary {
  id: number;
  invoice_uid: string;
  source: string;
  mime_type: string;
  file_size_bytes: number;
  status: InvoiceStatus;
  supplier_id: number | null;
  supplier_name: string | null;
  extracted_supplier_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  currency: string;
  total_paise: number | null;
  payment_status?: "UNPAID" | "PARTIAL" | "PAID" | string;
  paid_paise?: number;
  due_date?: string | null;
  paid_at?: string | null;
  payment_note?: string | null;
  line_count: number;
  retry_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface InvoiceDetail extends InvoiceSummary {
  subtotal_paise: number | null;
  tax_paise: number | null;
  tax_breakdown: Record<string, unknown> | null;
  reviewed_by: number | null;
  reviewed_at: string | null;
  rejection_reason: string | null;
  duplicate_posted_invoice_uid?: string | null;
  lines: InvoiceLine[];
}

export interface InvoiceListResponse {
  items: InvoiceSummary[];
  total: number;
  status_counts: Record<string, number>;
}

export interface ReviewLinePayload {
  id?: number | null;
  line_number: number;
  raw_product_name?: string | null;
  product_id: number | null;
  verified_quantity: string | null;
  verified_unit: string | null;
  verified_line_total_paise: number | null;
  is_verified: boolean;
  create_sku?: ProposedSku | null;
}

export interface ReviewUpdatePayload {
  supplier_id?: number | null;
  supplier_name?: string | null;
  invoice_number?: string | null;
  invoice_date?: string | null;
  subtotal_paise?: number | null;
  tax_paise?: number | null;
  total_paise?: number | null;
  lines: ReviewLinePayload[];
}

export interface ProductQuick {
  id: number;
  sku_code: string;
  name: string;
  brand: string | null;
  pack_size_label: string;
  pack_value: string;
  pack_unit: string;
  canonical_unit_key: string;
  is_active: boolean;
}

export interface SupplierQuick {
  id: number;
  name: string;
  normalized_name: string;
  phone: string | null;
  gstin: string | null;
  is_active: boolean;
}
