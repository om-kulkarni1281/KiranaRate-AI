# SKU Matching, Unit Normalization & Price Intelligence

KiranaIQ V2 compares historical supplier rates **strictly on verified comparable units**. It avoids heuristic guesses on bulk containers and frames every metric strictly as historical purchase intelligence.

---

## 1. Canonical SKUs & Raw Description Matching

- **Duplicate Product Prevention (`catalog.py` & `entities.py`):**
  Each `Product` stores `normalized_name` (lowercased collapsed whitespace) and `canonical_unit_key` enforced by unique partial index `uq_products_name_unit`. Creating two SKUs with identical normalized name and canonical pack unit returns `409 Conflict`.
- **Automatic Suggestion (`sku_matcher.py`):**
  Matches raw extracted `product_name` + `pack_size` against active SKUs using normalized token overlap and canonical pack-key alignment, outputting a confidence score (`0–100`) for human verification in Review. Unmapped lines can also be linked batch-wise via **Products → Map Raw Lines**.

---

## 2. Strict Unit Normalization (`unit_normalization.py`)

### Physical Unit Dimensions

| Dimension | Supported Tokens (normalized) | Base Unit | Conversion Factor |
| :--- | :--- | :--- | :--- |
| Mass | `mg`, `g`/`gm`/`gms`/`gram`, `kg`/`kgs`/`kilo` | `g` | `0.001`, `1`, `1000` |
| Volume | `ml`/`mls`/`milliliter`, `l`/`ltr`/`ltrs`/`litre` | `ml` | `1`, `1000` |
| Count | `piece`/`pc`/`pcs`, `dozen`/`dz`/`doz` | `piece` | `1`, `12` |
| Single Pack | `pack`/`pkt`/`pck`, `pouch`/`pch`, `bag`, `bottle`/`btl`, `jar`, `tin`, `can`, `unit` | Matches Product's `canonical_unit_key` (`1` billed pack = `1` product pack) | `1 × pack_value` |

### Strict Guardrails

1. **Cross-Pack Conversion:** If `Madhur Sugar (1 kg)` (`canonical_unit_key = 1000_g`) is billed on one invoice in `kg` (`₹500 / 10 kg` → `₹50.00 / 1000_g`) and on another in `500g` (`₹460 / 10 packs` where SKU is `500_g` vs `₹460 / 10000 g`), normalized unit rates convert mathematically to comparable standard base rates (`compute_standard_base_rate`: `₹/kg`, `₹/L`, `₹/piece`).
2. **Incompatible Dimensions Rejected (`422`):** Attempting to approve a volume SKU (`1000_ml`) with a mass unit (`kg`) raises `IncompatibleUnitError` → HTTP `422`.
3. **Ambiguous Bulk Containers Excluded (`is_comparable = False`):** Tokens such as `carton` (`ctn`), `box`, `case`, `crate`, `bundle`, `tray`, `sack`, or unrecognized compound strings are accepted into the accounting ledger (`Purchase`) with their raw billed amount preserved, **but automatically flagged `is_comparable = False`** with an explicit `exclusion_reason` so they never distort supplier price comparisons.

---

## 3. Historical Price Comparison Metrics (`procurement_intel.py`)

For each `(product_id, canonical_unit_key)` group with `is_comparable = True` within the lookback window:

- **Latest Rate:** Most recent chronological verified purchase (`purchase_date`, `id`).
- **Best Historical Rate:** Minimum `normalized_unit_price_paise` across comparable purchases in the window.
- **Highest Historical Rate:** Maximum `normalized_unit_price_paise` across comparable purchases in the window.
- **Historical Weighted Average:** Integer-rounded weighted mean `ROUND_HALF_UP(sum(net_amount_paise) / sum(normalized_quantity))`.
- **Rate Difference (`price_diff_paise` & `pct_diff`):** When `supplier_count >= 2`:
  - `price_diff_paise = highest_rate - best_rate`
  - `pct_diff = ((price_diff_paise / best_rate) * 100)` rounded to 2 decimal places (`ROUND_HALF_UP`)
  - `is_meaningful_gap = (supplier_count >= 2) and (price_diff_paise >= min_gap_paise) and (pct_diff >= min_gap_pct)`

> **Important Methodology Disclaimer:** All outputs explicitly state: *"All comparisons reflect verified historical purchase invoices only — not guaranteed current supplier quotations. Confirm live rates before ordering."* KiranaIQ does not fabricate supplier quotes or project guaranteed savings.
