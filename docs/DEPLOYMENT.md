# Deployment & Operations Guide

KiranaIQ V2 runs cleanly as a single-tenant containerized or VM-hosted application using FastAPI + Uvicorn, a static React SPA served by Nginx, SQLite in WAL mode, and a persistent volume for uploaded invoice images.

> Full operator CLI details and container templates reside in [backend/Dockerfile](../backend/Dockerfile), [frontend/Dockerfile](../frontend/Dockerfile), [frontend/nginx.conf](../frontend/nginx.conf), and [DATABASE.md](DATABASE.md).

---

## 1. Architecture Components Requiring Persistence

1. **Database:** `data/kiranaiq_v2.db` (plus WAL sidecars `-wal`/`-shm` during runtime) — requires POSIX/local block storage (**not** ephemeral container layers or stateless serverless functions).
2. **Invoice Vault:** `storage/invoices/` — uploaded bill JPEGs/PNGs referenced by `invoices.image_path`.
3. **Environment Secrets:** `.env` or secret manager (`SECRET_KEY`, `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`).
4. **HTTPS Endpoint:** Required for `APP_ENV=production` (`Secure` session cookie) and Telegram `setWebhook`.

---

## 2. Deployment Hosting Options Comparison

| Option | Estimated Monthly Cost | Ease of Setup | Persistent Disk / SQLite WAL Fit | Reliability & Recovery | Scalability |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Single Linux VPS + Docker / Systemd + Nginx / Caddy** *(e.g., Hetzner, DigitalOcean, Lightsail)* | Low fixed cost (~US\$4–\$6/mo VPS + domain; free TLS via Let's Encrypt) | Moderate (~20–30 min initial setup) | **Excellent** — native local SSD block volume supports SQLite WAL + `storage/invoices/` directly | **High** for single store (`systemd`/Docker restart policies + local WAL backup cron) | Vertical scaling easily handles single-store or small multi-branch workloads |
| **PaaS with Persistent Volume** *(e.g., Fly.io Machine + Volume, Render Web Service + Persistent Disk, Railway + Volume)* | Free/hobby tiers often lack disks or sleep; persistent disk + always-on compute ~US\$5–\$15/mo | High (Git push + volume mount) | **Good** when pinned to 1 instance + attached persistent volume (`/app/data` + `/app/storage`) | **High** managed restarts & automatic TLS, must ensure 1 machine count so SQLite WAL isn't split across nodes | Must migrate SQLite → PostgreSQL + S3 before horizontal (`>1` replica) scaling |
| **Self-Hosted On-Store Mini-PC / Store Server + Cloudflare Tunnel** | Zero cloud compute cost (existing hardware/electricity only; domain optional) | Moderate | **Excellent** — keeps sensitive supplier invoices on physical store premises | Depends on store power/internet (pair with UPS + `backup_db.py` offsite sync) | Single-store local |
| **Serverless / Edge Platforms** *(Vercel Functions, AWS Lambda, stateless containers without volumes)* | Usage-based | Not suitable as-is | **Incompatible** — ephemeral filesystems lose SQLite DB & `storage/invoices/`, and `BackgroundTasks` abort after HTTP response | Unreliable for local SQLite + background scans | Requires Postgres + Object Storage + external queue refactor |

**Cost & Free-Tier External APIs:**
- **Telegram Bot API:** Free to use via `@BotFather`.
- **Google Gemini Flash (`gemini-2.5-flash`):** Google AI Studio offers a rate-limited free tier for evaluation and low-volume usage; higher commercial throughput uses pay-as-you-go token pricing. Monitor usage cleanly before scaling.

---

## 3. Container Templates Included

- **Backend ([backend/Dockerfile](../backend/Dockerfile)):** Python `3.12-slim`, installs `backend/requirements.txt`, creates `/app/data`, `/app/storage/invoices`, `/app/backups`, runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000`, and defines a Docker `HEALTHCHECK` against `/ready`.
- **Frontend ([frontend/Dockerfile](../frontend/Dockerfile) + [frontend/nginx.conf](../frontend/nginx.conf)):** Multi-stage Node 22 build → Nginx 1.27 static serving with `client_max_body_size 6m`, security headers, `/api/`, `/health`, and `/ready` reverse proxy to `backend:8000`.

---

## 4. Production Launch Checklist

1. Set `APP_ENV=production` and a unique 48+ byte `SECRET_KEY` in production environment.
2. Configure exact HTTPS origin(s) in `CORS_ORIGINS`.
3. Enable `RATE_LIMIT_ENABLED=true`.
4. Confirm `alembic upgrade head` completes cleanly on persistent volume.
5. Configure live `AI_PROVIDER=gemini` (with `GEMINI_API_KEY`) and/or `NOTIFICATION_PROVIDER=telegram` (with `TELEGRAM_BOT_TOKEN` & `TELEGRAM_WEBHOOK_SECRET`).
6. Register Telegram webhook over HTTPS:
   ```bash
   curl -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
     -H "Content-Type: application/json" \
     -d '{"url":"https://your-domain.example/api/v1/webhooks/telegram","secret_token":"YOUR_TELEGRAM_WEBHOOK_SECRET"}'
   ```
7. Schedule periodic WAL-safe backups of DB (`backend/scripts/backup_db.py backup`) and `storage/invoices/`.
8. Verify `GET /health` and `GET /ready` return HTTP `200`.
9. Optional operational note: quiet-hour / digest pending notifications are dispatched on startup, invoice approvals, test notifications, and manual retries; add a periodic cron trigger (or dedicated worker loop) if unattended timed flush of deferred digests is required.
