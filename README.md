# KiranaIQ V2

**AI-Powered Retail Procurement Intelligence Platform for Indian Kirana Stores.**

KiranaIQ V2 helps shop owners scan distributor purchase bills, verify extracted quantities and prices in a dedicated two-panel workspace, maintain an atomic INR purchase ledger, compare normalized supplier rates across pack sizes, and receive rate alerts over Telegram.

> **Core Workflow:** `Scan Bills` → `Verify Purchases` → `Maintain Price History` → `Compare Suppliers` → `Discover Rate Differences`

---

## Key Capabilities

- **Invoice Management & Two-Panel Review:** Upload JPEG/PNG invoices via the web dashboard, validate magic bytes, image dimensions, and SHA-256 hashes (preventing duplicates), extract line items with **Google Gemini Flash** (`google-genai`) or deterministic mock extraction, inspect side-by-side in a Two-Panel Review workspace, and approve atomically into the `purchases` ledger.
- **Products & Suppliers Catalog:** Canonical SKU registry (`normalized_name` + `canonical_unit_key` deduplication), raw invoice description mapping, and verified supplier statistics (verified invoice count, spend, and latest purchase dates).
- **Strict Unit Normalization:** Converts unambiguous physical measurements (`mg`/`g`/`kg`, `ml`/`l`, `piece`/`dozen`) and discrete consumer packs (`pack`, `pouch`, `bottle`, `jar`, etc.) while strictly rejecting incompatible physical dimensions (`422`) and excluding ambiguous bulk containers (`carton`, `box`, `case`) from cross-supplier comparison.
- **Cross-Supplier Price Intelligence:** Tracks **Latest Rate**, **Best Historical Rate**, and **Historical Weighted Average**, INR and percentage spreads, Recharts trend visualizations, and an explicit historical-rate disclaimer (verified invoice records only, not live supplier quotations).
- **Telegram Alerts & Delivery History:** Secure Telegram linking using SHA-256 hashed, single-use, expiring `/start` verification tokens, fail-closed webhook authentication (`X-Telegram-Bot-Api-Secret-Token`), IST quiet hours, frequency digests (`IMMEDIATE`, `HOURLY_DIGEST`, `DAILY_DIGEST`), bounded exponential backoff retries, startup lock recovery, and an Alerts + Notification History audit UI.
- **Security & Production Hardening:** Single-admin PBKDF2-HMAC-SHA256 (`200,000` rounds) auth, HTTP-only session cookies, CSRF tokens, sliding-window IP rate limiting and login lockouts with stale-key pruning, OWASP CSV formula neutralization, WAL-safe SQLite online backup/restore CLI, and `/health` + `/ready` checks.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React + TypeScript + Vite<br/>Tailwind · Recharts · TanStack Query"] -->|"/api/v1/* & /health & /ready<br/>Session Cookie + X-CSRF-Token"| API["FastAPI Backend"]
    API --> AUTH["Auth & Security<br/>PBKDF2 · CSRF · Rate Limiter"]
    API --> SCAN["Scan Worker & Invoice Intake<br/>Magic Bytes · Dimension Guard · SHA-256"]
    SCAN -->|"InvoiceExtractor"| GEM["Gemini Flash / Mock Extractor"]
    API --> VER["Verification Service<br/>Single-TX Approval + Unit Normalization"]
    VER --> DB[("SQLite (WAL Mode)<br/>Alembic Managed")]
    API --> INTEL["Procurement Intelligence & Ledger<br/>Historical Comparisons · CSV Export"]
    VER -->|"Post-Commit Background Task"| ALERTS["Alert Engine & Notification Queue<br/>Quiet Hours · Digest · Backoff Retries"]
    ALERTS -->|"NotificationProvider"| TG["Telegram Bot API / Mock Provider"]
    TG -->|"Webhook (X-Telegram-Bot-Api-Secret-Token)"| API
```

---

## UI Modules

The application shell uses a responsive collapsible sidebar across 8 routes (plus isolated Phase 2A visual previews at `/preview/overview`, `/preview/invoices`, and `/preview/review`):

| Route | Screen | Purpose |
| :--- | :--- | :--- |
| `/` | **Overview** | Verified 30-day spend KPIs, Recharts spend trend, supplier insights, recent invoices, and historical spreads |
| `/invoices` | **Invoices** | Drag-and-drop invoice upload, status filter tabs, search, retry scan, and navigation to review |
| `/invoices/:id` | **Invoice Review** | Two-panel workspace: zoomable original bill image (left) + editable line-by-line review & atomic Approve/Reject (right) |
| `/products` | **Products** | Canonical SKU CRUD, category/active filters, canonical base units, and unmapped raw-line mapping modal |
| `/suppliers` | **Suppliers** | Distributor CRUD, GSTIN/phone directory, verified spend stats, and supplier purchase history modal |
| `/intelligence` | **Price Intelligence** | Multi-supplier historical rate comparison, INR/`%` spreads, excluded bulk container reasons, and Recharts line trend |
| `/ledger` | **Purchase Ledger** | Filterable, sortable, paginated verified purchase ledger and OWASP-safe CSV export |
| `/alerts` | **Alerts** | Price-gap alerts (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`) and Telegram delivery audit logs with manual retry |
| `/settings` | **Settings** | Owner account session details, system health, Telegram verification token linking, test alert, and preferences |

---

## Quick Start

Full instructions live in [docs/SETUP.md](docs/SETUP.md). Summary:

```bash
# 1. Configure environment
cp .env.example .env

# 2. Backend dependencies & database migrations
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd backend
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
# 3. Frontend dependencies & dev server
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` — if no administrator exists yet, `/setup` creates the initial store owner account and redirects to `/login`.

---

## Documentation Index

| Document | Contents |
| :--- | :--- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System layers, frontend/backend modules, providers, and transaction boundaries |
| [docs/SETUP.md](docs/SETUP.md) | Clean local setup, migrations, startup, initial admin creation, and verification |
| [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) | Complete `.env` variable reference, defaults, and production requirements |
| [docs/DATABASE.md](docs/DATABASE.md) | SQLite WAL schema, ER diagram, Alembic revisions, and online backup/restore CLI |
| [docs/API.md](docs/API.md) | Implemented REST & webhook endpoints with request/response JSON examples |
| [docs/INVOICE_WORKFLOW.md](docs/INVOICE_WORKFLOW.md) | Upload security, background scan worker, human verification, and atomic ledger posting |
| [docs/PRICE_INTELLIGENCE.md](docs/PRICE_INTELLIGENCE.md) | SKU matching, strict unit normalization rules, historical spreads, and disclaimers |
| [docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md) | Telegram Bot token linking, webhook verification, alert triggers, quiet hours, and retries |
| [docs/TESTING.md](docs/TESTING.md) | Automated backend/frontend test suites, security checks, and manual verification |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production deployment templates, hosting/cost comparison, and operational checklist |
| [CHANGELOG.md](CHANGELOG.md) | Phase-by-phase development milestones aligned with Git history |
