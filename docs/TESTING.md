# Testing & Verification Guide

KiranaIQ V2 maintains automated backend (`pytest`) and frontend (`Vitest` + React Testing Library) test suites using isolated temporary SQLite databases and deterministic mock AI/notification providers — never sending real external API calls or touching production/V1 data.

---

## 1. Quick Test Commands

### Backend (`36 tests`)
```bash
cd backend
pytest -v
```

### Frontend (`6 files, 17 tests` + TypeScript Build + Audit)
```bash
cd frontend
npm test
npm run build
npm audit --omit=dev
```

---

## 2. Backend Test Coverage (`backend/tests/`)

| Suite File | Focus Areas Covered |
| :--- | :--- |
| `unit/test_security.py` | PBKDF2 hashing/verification, username/email/password validation, CSRF tokens, sliding-window rate limiter, login lockout tracker |
| `unit/test_security_hardening.py` | OWASP CSV formula neutralization (`=`, `+`, `-`, `@`, `\t`, `\r`, whitespace-prefixed), oversized pixel dimension rejection (`422`), vault path traversal normalization, scan error API-key & path scrubbing, stale-key eviction |
| `unit/test_ai_and_intake.py` | JPEG/PNG magic byte validation, null-preserving mock & Gemini extractors, SHA-256 deduplication & rejected re-upload, scan worker retries & double-claim prevention |
| `unit/test_unit_normalization.py` | Canonical unit keys (`1000_g`, `1500_ml`), cross-pack conversion (`1kg` vs `500g`), discrete pack units, ambiguous container exclusions, incompatible dimension errors |
| `unit/test_notifications_core.py` | Expiring single-use Telegram link tokens & replay defense, fail-closed webhook secret check, token scrubbing, `SUPPLIER_GAP` / variance dedup, overnight quiet hours, category filters, bounded backoff & recovery |
| `integration/test_health_and_auth.py` | Alembic schema creation (`alembic upgrade head`), `/health`, initial `/setup` lockout, `/login` + `/logout`, rate limit enforcement (`429`) |
| `integration/test_invoices_pipeline.py` | Upload + background scan, oversized rejection (`413`), draft review, rejection, duplicate posted-bill guard (`409`), atomic rollback on posting failure, failed scan + rescan recovery |
| `integration/test_catalog_and_ledger.py` | Product duplicate guard (`409`), immutable unit key after purchase, raw-line mapping, supplier stats/history, ledger filtering & CSV export |
| `integration/test_intelligence_and_overview.py` | Cross-supplier spread calculation (`8.70%` on `500g` vs `1kg`), carton exclusion, lookback/threshold filtering, DB-to-overview reconciliation |
| `integration/test_notifications_api.py` | Unauthorized webhook rejection (`401`), secret non-exposure, live webhook linking, test alert, invoice approval -> alert -> failed send -> manual retry |
| `integration/test_e2e_hardening.py` | Complete end-to-end procurement + security + SQLi check + SQL pagination + CSV safety + `/ready` probe + WAL online backup & restore roundtrip |

---

## 3. Frontend Test Coverage (`frontend/src/test/`)

| Test File | Focus Areas Covered |
| :--- | :--- |
| `authFlow.test.tsx` | First-time `/setup` routing and `/login` redirect into authenticated `AppShell` |
| `appShellAndOverview.test.tsx` | Navigation across all 8 production routes, zero mock-data leaks, zero console errors, sidebar collapse persistence, `Ctrl+B` shortcut, mobile drawer scroll-lock |
| `previews.test.tsx` | Isolated Phase 2A visual preview routes (`/preview/overview`, `/preview/invoices`, `/preview/review`) |
| `invoicesWorkflow.test.tsx` | Invoice listing, upload modal file-type validation, Two-Panel Review controls, null discount handling, atomic approve flow |
| `procurementPages.test.tsx` | Products creation/canonical unit UI, Suppliers history modal, Purchase Ledger CSV export, Price Intelligence chart & exclusion alerts |
| `notificationsPages.test.tsx` | Alerts disclaimer banner, acknowledge flow, Notification History failed log retry, Settings Telegram linking token, test notification & preferences save |
