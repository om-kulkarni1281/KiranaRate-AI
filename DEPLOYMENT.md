# KiranaIQ V2 — Production Operations & Deployment Guide

> See also [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the full hosting & cost comparison, [docs/DATABASE.md](docs/DATABASE.md) for schema details, and [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) for every `.env` variable.

## 1. Prerequisites
- **Python:** 3.12+ (tested on Python 3.14.4)
- **Node.js:** 20+ / npm 10+ (tested on Node 24)
- **SQLite:** 3.35+ (enabled with WAL mode and foreign key constraints in `app/core/database.py`)

---

## 2. Environment Configuration
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set critical production values in `.env`:
   - `APP_ENV=production`
   - `SECRET_KEY`: generate a persistent 48+ byte secret (`python -c "import secrets; print(secrets.token_urlsafe(48))"`)
   - `CORS_ORIGINS`: exact HTTPS frontend origin(s), e.g. `https://kiranaiq.example.com`
   - `AI_PROVIDER=gemini`, `GEMINI_API_KEY=<key>`, `GEMINI_MODEL=gemini-2.5-flash`
   - `NOTIFICATION_PROVIDER=telegram`, `TELEGRAM_BOT_TOKEN=<token>`, `TELEGRAM_BOT_USERNAME=<handle>`, `TELEGRAM_WEBHOOK_SECRET=<random-secret>`

> **Security Note:** Never commit `.env`, SQLite `*.db*` files, or uploaded receipt images in `storage/invoices/` to Git. In `APP_ENV=production`, HTTPS is required so `SessionMiddleware` sets the `Secure` attribute on `kiranaiq_v2_session`.

---

## 3. Installation & Database Migrations

### Backend
```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

cd backend
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend
```bash
cd frontend
npm ci
npm run build
# Preview static bundle or serve frontend/dist via Nginx (see frontend/nginx.conf)
```

---

## 4. Health & Readiness Checks
- **Liveness:** `GET /health` — returns application name, environment, database connectivity, active AI provider, and active notification provider (no secrets exposed).
- **Readiness:** `GET /ready` — probes SQLite (`SELECT 1`) and returns HTTP `503 Service Unavailable` when the database cannot be reached.

---

## 5. SQLite WAL-Safe Backup & Restore
KiranaIQ V2 runs SQLite in **WAL (`journal_mode=WAL`)** mode. Never copy `.db` files with `cp` while the server is running, as uncommitted WAL frames reside in `-wal`.

Use the bundled online backup CLI (`sqlite3.Connection.backup()` + `PRAGMA integrity_check`):

### Create Verified Backup
```bash
cd backend
python scripts/backup_db.py backup --source ../data/kiranaiq_v2.db --out-dir ../backups --keep 14
```
Also back up the uploaded invoice vault (`storage/invoices/`) alongside DB snapshots.

### Restore Verified Backup
1. Stop the backend server before restoring.
2. Run:
   ```bash
   cd backend
   python scripts/backup_db.py restore --backup ../backups/kiranaiq_v2_<timestamp>.db --target ../data/kiranaiq_v2.db
   ```
3. Restart `uvicorn app.main:app` (startup hooks automatically release stale scan or notification locks via `recover_interrupted_scans` and `recover_interrupted_notifications`).

---

## 6. Telegram Webhook Registration
Expose HTTPS to `/api/v1/webhooks/telegram` and register the webhook with matching `TELEGRAM_WEBHOOK_SECRET`:
```bash
curl -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://your-domain.example/api/v1/webhooks/telegram","secret_token":"YOUR_TELEGRAM_WEBHOOK_SECRET"}'
```
Requests without a matching `X-Telegram-Bot-Api-Secret-Token` fail closed with HTTP `401`.

---

## 7. Automated Verification Commands
```bash
# Backend unit + integration + E2E + security tests
cd backend && pytest -v

# Frontend unit/component tests + TypeScript typecheck + production bundle
cd frontend && npm test && npm run build
```
