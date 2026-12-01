# Changelog

All notable KiranaIQ V2 milestones, matching commits on `main`.

## Phase 6 — Testing, Security & Production Hardening
- **`ecd0abd`** (`chore(production)`): Added `DEPLOYMENT.md`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, expanded `.env.example` with Telegram variables, and configured Vite `manualChunks` splitting (`vendor-react`, `vendor-charts`, `vendor-query`).
- **`1a5bdd4`** (`test,ops`): Added WAL-safe online SQLite backup/restore CLI (`backend/scripts/backup_db.py`) and full end-to-end hardening integration tests (`backend/tests/integration/test_e2e_hardening.py`).
- **`66758df`** (`hardening(security,perf)`): Enforced JPEG/PNG pixel and decompression-bomb bounds (`MAX_IMAGE_DIMENSION = 10_000`, `MAX_IMAGE_PIXELS = 25_000_000`), expanded OWASP CSV formula injection neutralization (`\t`, `\r`, whitespace-prefixed formulas), scrubbed API keys in scan errors, added stale-key eviction in rate limiters and lockouts, added `GET /ready` (`503` on DB outage), and moved paginated list queries to SQL `COUNT`/`SUM` + `LIMIT`/`OFFSET`.

## Phase 5 — Notifications & Automation
- **`05b69cf`** (`feat(notifications-ui)`): Implemented `AlertsPage` (Price Alerts + Notification History audit tabs + retry button), enhanced `SettingsPage` (Telegram token linking UI, test notification, preferences, category chips, IST quiet hours), and added `notificationsPages.test.tsx`.
- **`26b5622`** (`feat(notifications-api)`): Added `/api/v1/alerts`, `/api/v1/notifications/*`, fail-closed `/api/v1/webhooks/telegram` (`X-Telegram-Bot-Api-Secret-Token`), startup lock recovery (`recover_interrupted_notifications`), post-approval background alert hook, and `test_notifications_api.py`.
- **`8a3f19b`** (`feat(notifications)`): Added Alembic revision `ced6f2a0b72f`, `NotificationPreference` and `TelegramLinkToken` models, `NotificationProvider` (`TelegramNotificationProvider`, `MockNotificationProvider`), `alert_engine.py`, `telegram_linking.py`, `notification_service.py` (quiet hours, digests, bounded exponential backoff), and `test_notifications_core.py`.

## Phase 4 — Procurement Intelligence
- **`9080bdb`** (`feat(procurement-ui)`): Implemented `ProductsPage`, `SuppliersPage`, `PurchaseLedgerPage`, `PriceIntelligencePage`, DB-backed `OverviewPage`, and `procurementPages.test.tsx`.
- **`5f43dcb`** (`feat(intelligence)`): Implemented cross-supplier comparison aggregations, historical average/best/latest rate computation, exclusion tracking, and overview dashboard endpoint + `test_intelligence_and_overview.py`.
- **`f2ab4e3`** (`feat(procurement)`): Added Alembic revision `552179aedbfe`, shared `unit_normalization.py` (strict dimension compatibility + ambiguous container exclusion), Products & Suppliers CRUD, raw-line mapping, and Purchase Ledger + CSV export APIs.

## Phase 3 — Invoice Management
- **`d889112`** (`feat(invoices-ui)`): Implemented production `InvoicesPage` (drag-and-drop upload modal, filters) and Two-Panel `InvoiceReviewPage` (image zoom/rotate controls, SKU dropdown, nullable fields, balance validation, Approve/Reject).
- **`1f06a17`** (`feat(invoices)`): Implemented atomic draft edits, rejection, and single-transaction invoice approval + `purchases` ledger posting (`verification.py`) with duplicate posted-bill guard.
- **`6935599`** (`feat(invoices)`): Implemented upload validation, SHA-256 deduplication, vault storage (`invoice_intake.py`), `GeminiInvoiceExtractor` / `MockInvoiceExtractor`, and background `scan_worker.py` with startup scan recovery.

## Phase 2 & Phase 2A — UI Foundation & Previews
- **`46e0e4c` / `c44e5e5`** (`feat(ui)`): Implemented production design tokens, reusable UI primitives, responsive collapsible `AppShell`, 8-route scaffolding, and production `OverviewPage`.
- **`85afeea` / `cda9d4d`** (`feat(ui-preview)`): Created and verified isolated Phase 2A visual previews (`/preview/overview`, `/preview/invoices`, `/preview/review`).

## Phase 1 — Project Foundation
- **`17f9321`** (`feat(v2)`): Initialized FastAPI backend, Alembic baseline (`9462e51e1b78`), SQLite WAL engine, PBKDF2-HMAC-SHA256 single-admin auth + CSRF/rate-limiting, and React/Vite/Tailwind TypeScript frontend.
- **`bfa76dd`** (`chore`): Prepared clean V2 branch while preserving legacy V1 files (`bills.db`, `data/kirana_iq.db`, `.env`, `media/`).
