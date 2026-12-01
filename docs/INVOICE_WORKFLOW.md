# Invoice Upload, Scanning & Atomic Verification Workflow

KiranaIQ V2 separates **bill intake**, **AI extraction**, and **accounting verification** so uncertain OCR output never corrupts financial records automatically.

---

## 1. Invoice Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> QUEUED: POST /api/v1/invoices/upload
    QUEUED --> SCANNING: Atomic worker claim
    SCANNING --> PENDING_REVIEW: AI extraction succeeded
    SCANNING --> SCAN_FAILED: Retries exhausted / read error
    SCAN_FAILED --> QUEUED: POST /invoices/{id}/rescan
    PENDING_REVIEW --> QUEUED: POST /invoices/{id}/rescan
    PENDING_REVIEW --> REJECTED: POST /invoices/{id}/reject
    PENDING_REVIEW --> APPROVED: Validation & balance checks pass
    APPROVED --> POSTED: Atomic DB commit (Invoice + Purchases)
```

---

## 2. Stage 1 — Upload Validation & Deduplication (`invoice_intake.py`)

1. **Bounded Streaming Read:** Reads upload chunks up to `MAX_UPLOAD_SIZE_MB` (default `5 MB`), returning `413 Content Too Large` immediately on oversize streams and `422` on empty files.
2. **Magic-Byte & Dimension Verification (`detect_valid_image_mime`):**
   - Verifies JPEG (`FF D8 FF`) or PNG (`89 50 4E 47 0D 0A 1A 0A`) magic bytes.
   - Enforces header pixel bounds (`MAX_IMAGE_DIMENSION = 10_000`, `MAX_IMAGE_PIXELS = 25_000_000`) and catches `Image.DecompressionBombError` before calling `Image.verify()`.
3. **SHA-256 Deduplication:** Computes `image_sha256`. Any non-`REJECTED` invoice with an identical hash triggers `409 Conflict`. Rejected uploads may be re-submitted cleanly.
4. **Vault Containment:** Saves files strictly inside `V2_STORAGE_DIR` as `INV-YYYYMMDD-<8HEX>.<ext>`, validating `resolve_stored_image_path` against `is_relative_to(base)`. If DB insertion fails, the orphaned file is unlinked automatically.

---

## 3. Stage 2 — Background AI Extraction (`scan_worker.py`)

- **Atomic Claim:** `claim_invoice_for_scan` performs `UPDATE invoices SET status='SCANNING' WHERE id=:id AND status='QUEUED'`. Concurrent workers cannot double-scan the same invoice.
- **Startup Crash Recovery:** On startup (`app/main.py` lifespan), `recover_interrupted_scans` resets any lingering `SCANNING` invoices back to `QUEUED`.
- **Null-Preserving Extraction (`GeminiInvoiceExtractor` / `MockInvoiceExtractor`):**
  - Network calls execute **outside** DB transactions.
  - Transient errors (`429`, `5xx`, timeouts) retry up to `3` attempts with linear delay; error messages scrub paths and API keys via `sanitize_scan_error`.
  - Gemini prompt forbids fabricating illegible values (`null` returned instead) and preserves printed descriptions verbatim in `raw_product_name`.
  - `sku_matcher.py` populates initial `product_id` suggestions, always leaving `is_verified = False` until human confirmation.

---

## 4. Stage 3 — Two-Panel Review & Single-Transaction Posting (`verification.py`)

1. **Two-Panel UI (`InvoiceReviewPage.tsx`):** Left panel displays the receipt with zoom (`50%–250%`), rotate, and reset controls; right panel allows draft saving (`PUT /review`), quick supplier/SKU creation, line edits, and balance verification.
2. **Atomic Approval (`approve_and_post_invoice`):** Inside ONE database transaction:
   - Confirms `status == PENDING_REVIEW`, resolved active `Supplier`, `invoice_number`, `invoice_date`, and non-negative `total_paise`.
   - Enforces posted bill uniqueness on `(supplier_id, invoice_number, invoice_date)` (`409 Conflict`).
   - Validates every line has `is_verified == True`, an active `Product`, positive quantity, non-empty unit, and non-negative total.
   - Verifies balance reconciliation: either `sum(line_totals) == total_paise` or `sum(line_totals) + tax_paise == total_paise` (using exact integer **largest-remainder tax allocation** so paise never drift by rounding).
   - Runs strict physical unit normalization (`normalize_purchase_for_product`); incompatible physical units (e.g., `kg` on a liquid `1000_ml` SKU) raise `422` and roll back the entire transaction.
   - Inserts `Purchase` rows, marks `Invoice.status = POSTED`, and commits atomically.
3. **Post-Commit Alert Trigger:** Only after the ledger commit succeeds, FastAPI `BackgroundTasks` invokes `process_alerts_and_enqueue_after_posting` so alert/notification errors never roll back verified accounting records.
