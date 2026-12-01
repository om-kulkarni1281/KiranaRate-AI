# System Architecture

KiranaIQ V2 is structured as a single-tenant retail procurement application with a **React/TypeScript SPA frontend** communicating over same-origin HTTP-only session cookies and CSRF headers with a **FastAPI REST backend** backed by **SQLite (WAL mode)**.

---

## 1. High-Level Topology

```text
Browser / React SPA (frontend/)
  ├── Protected AppShell (/ , /invoices, /invoices/:id, /products, /suppliers, /intelligence, /ledger, /alerts, /settings)
  ├── Isolated Visual Previews (/preview/overview, /preview/invoices, /preview/review)
  └── TanStack Query + typed fetch client (frontend/src/lib/api.ts)
         │  HTTPS / Vite dev proxy (/api, /health, /ready)
         ▼
FastAPI Application (backend/app/main.py)
  ├── Middleware: SecurityHeadersMiddleware, SessionMiddleware, CORSMiddleware
  ├── API Routes (backend/app/api/routes/)
  │     ├── health.py         (/health, /ready)
  │     ├── auth.py           (/api/v1/auth/*)
  │     ├── invoices.py       (/api/v1/invoices/*)
  │     ├── catalog.py        (/api/v1/products/*, /api/v1/suppliers/*)
  │     ├── ledger.py         (/api/v1/purchases/*)
  │     ├── intelligence.py   (/api/v1/intelligence/*, /api/v1/dashboard/overview)
  │     └── notifications.py  (/api/v1/alerts/*, /api/v1/notifications/*, /api/v1/webhooks/telegram)
  ├── Domain Services (backend/app/services/)
  │     ├── invoice_intake.py       Upload validation, image dimension guard, SHA-256 dedup, vault I/O
  │     ├── scan_worker.py          Atomic QUEUED→SCANNING claiming, retries, startup recovery
  │     ├── sku_matcher.py          Token-similarity SKU suggestion
  │     ├── unit_normalization.py   Strict physical unit math & ambiguous container exclusion
  │     ├── verification.py         Single-transaction invoice approval + Purchase ledger posting
  │     ├── procurement_intel.py    Cross-supplier historical price analytics & overview KPIs
  │     ├── alert_engine.py         Idempotent SUPPLIER_GAP / HISTORICAL_SPIKE / THRESHOLD_CROSSED alerts
  │     ├── telegram_linking.py     SHA-256 token issuance/consumption, webhook secret verification, preferences
  │     └── notification_service.py Queueing, quiet hours, digests, bounded exponential backoff delivery
  └── Pluggable Providers (backend/app/providers/)
        ├── ai/             InvoiceExtractor protocol -> GeminiInvoiceExtractor | MockInvoiceExtractor
        └── notifications/  NotificationProvider ABC -> TelegramNotificationProvider | MockNotificationProvider
```

---

## 2. Backend Layering & Concurrency Rules

- **External Network Isolation:** Both `scan_invoice_by_id` (Gemini API) and `deliver_pending_notifications` (Telegram Bot API) read database state, close the DB session, perform external HTTP I/O outside any open transaction, and open a short write transaction strictly to commit outcomes. SQLite write locks are never held across network requests.
- **Atomic Ledger Posting:** `approve_and_post_invoice` validates supplier presence, bill uniqueness, line totals (including largest-remainder tax allocation when net subtotal + tax matches invoice total), active SKUs, and physical unit compatibility before flushing and transitioning `Invoice` (`PENDING_REVIEW` → `APPROVED` → `POSTED`) alongside all `Purchase` rows in a single DB transaction (`verification.py`). Any validation or `IntegrityError` triggers a full rollback.
- **Background Worker Claiming & Recovery:**
  - Scans claim rows atomically via `UPDATE invoices SET status='SCANNING' WHERE id=:id AND status='QUEUED'`. On startup, `recover_interrupted_scans` resets orphaned `SCANNING` rows back to `QUEUED`.
  - Notifications claim rows atomically via `locked_at` checks (`UPDATE notification_logs SET locked_at=:now WHERE id=:id AND status='PENDING' AND (locked_at IS NULL OR locked_at < :stale_cutoff)`). On startup, `recover_interrupted_notifications` clears stale `locked_at` values on `PENDING` logs without touching `SENT` logs.
- **Extensible Providers:**
  - Adding an OCR vendor only requires implementing `InvoiceExtractor.extract(image_bytes, mime_type) -> ExtractedInvoiceData`.
  - Adding a messaging channel (such as WhatsApp Business Cloud API in future) only requires subclassing `NotificationProvider` (`channel`, `send_message`) and registering it in `build_notification_provider`.

---

## 3. Frontend Architecture (`frontend/src/`)

- **Routing (`App.tsx`):** `ProtectedRoute` inspects `AuthContext` (`/api/v1/auth/status`): redirects to `/setup` when `needs_setup=true`, `/login` when unauthenticated, and mounts `AppShell` once authenticated.
- **API & CSRF Management (`lib/api.ts`):** Reads CSRF token from `/api/v1/auth/status`, `/auth/login`, and `/auth/logout`, attaching `X-CSRF-Token` automatically to non-GET/HEAD requests with `credentials: "include"`.
- **Precision Money Display (`lib/format.ts`):** All monetary calculations happen on the backend in **integer paise** (`total_paise`, `net_amount_paise`, `normalized_unit_price_paise`); frontend converts paise cleanly for `en-IN` INR rendering (`formatInrFromPaise`) and parses input back to integer paise (`inputToPaise`).
- **Build Chunking (`vite.config.ts`):** Splits `vendor-react`, `vendor-charts` (`recharts`), and `vendor-query` (`@tanstack/react-query`, `lucide-react`) cleanly during production builds.
