# KiranaIQ V2 — P5 Production Infrastructure & Scalability Runbook

## 1. SQLite vs PostgreSQL Assessment
- **Current Single-Node Deployment:** SQLite with `WAL` mode, `busy_timeout=5000`, and atomic `UPDATE ... WHERE status='QUEUED'` claiming handles low-to-moderate concurrent shop traffic on a single host.
- **When to Migrate to PostgreSQL:** When concurrent multi-worker write load increases (>20 concurrent shops uploading/scanning simultaneously) or when deploying horizontally across multiple backend replicas.
- **Zero-Data-Loss Migration Path:**
  1. Provision PostgreSQL 16 and set `V2_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/kiranaiq`.
  2. Run `alembic upgrade head` against the empty PostgreSQL database.
  3. Put the platform into **Maintenance Mode** via Super Admin Governance (`PATCH /api/v1/super-admin/governance/config`).
  4. Run `python -m scripts.migrate_sqlite_to_postgres --source-sqlite sqlite:////app/data/kiranaiq_v2.db --target-postgres postgresql+psycopg://...`.
  5. Verify 100% row-count parity across all 17 tables, switch `V2_DATABASE_URL`, and disable Maintenance Mode.
  6. **Rollback:** Keep the pre-maintenance SQLite file + backup intact; revert `V2_DATABASE_URL` to SQLite if any issue is observed.

## 2. Dedicated Background Worker
- Single-host dev continues running with the in-process sweep loop.
- Scaled deployments can run `docker compose --profile scaled up -d` (or `python -m scripts.worker --interval 15`) with `NOTIFICATION_SWEEP_ENABLED=false` on the API container so scanning, Telegram polling, notification delivery, and observability rollup flushing run in an isolated worker process.

## 3. Encrypted Offsite Backups & Security Checklist
- Set `KIRANAIQ_BACKUP_PASSPHRASE` (min 8 chars) in `.env.v2` (never committed) so `scripts.backup_db` encrypts mirrored backups with PBKDF2-SHA256 + AES-256-GCM (`KIQENC01`) and verifies SHA-256 via `latest_manifest.json`.
- Keep `docker-compose.yml` bound to `127.0.0.1:8080` for local deployments; for internet-facing deployments use `deploy/nginx/nginx.tls.conf.template` with `APP_ENV=production` (`session_https_only=True`, HSTS, CSRF, rate limiting, and `SECRET_KEY` >= 48 chars).
