# Database Schema, Migrations & Backups

KiranaIQ V2 uses **SQLite** configured with:
- `PRAGMA foreign_keys=ON`
- `PRAGMA journal_mode=WAL`
- `PRAGMA busy_timeout=5000`

All schema changes are managed strictly via **Alembic** (`backend/alembic/`). Monetary values are stored in **integer paise** (`1 INR = 100 paise`), and quantities use `NUMERIC(12, 3)`.

---

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o| notification_preferences : "configures"
    users ||--o{ telegram_link_tokens : "issues"
    users ||--o{ invoices : "reviews"
    suppliers ||--o{ invoices : "supplies"
    suppliers ||--o{ purchases : "billed"
    products ||--o{ invoice_lines : "maps_to"
    products ||--o{ purchases : "ledger_item"
    products ||--o{ price_alerts : "monitored_by"
    invoices ||--|{ invoice_lines : "contains"
    invoices ||--o{ purchases : "posts_atomically"
    invoice_lines ||--o| purchases : "posts_to"
    purchases ||--o{ price_alerts : "triggers"
    price_alerts ||--o{ notification_logs : "dispatches"
```

---

## 2. Core Tables

| Table | Purpose & Key Integrity Constraints |
| :--- | :--- |
| `users` | Single store owner account (`username`, `email` unique), `password_hash`, optional `telegram_chat_id`, `telegram_username`, `telegram_linked_at`. |
| `suppliers` | Distributor directory (`normalized_name` unique index prevents near-duplicate supplier creation), `phone`, `gstin`, `is_active`. |
| `products` | Canonical SKU catalog (`sku_code` unique, partial unique index `uq_products_name_unit` on `(normalized_name, canonical_unit_key)`), `category`, `pack_size_label`, `pack_value`, `pack_unit`, `canonical_unit_key`. |
| `invoices` | Uploaded bill metadata (`invoice_uid` unique, `image_sha256`), `status` (`QUEUED`, `SCANNING`, `PENDING_REVIEW`, `APPROVED`, `POSTED`, `REJECTED`, `SCAN_FAILED`), extracted JSON (`raw_ai_json`), partial unique indexes on non-rejected SHA-256 and `(supplier_id, invoice_number, invoice_date)` for posted bills. |
| `invoice_lines` | Raw AI-extracted descriptions preserved verbatim (`raw_*`) alongside human-verified `product_id`, `verified_quantity`, `verified_unit`, `verified_line_total_paise`, `is_verified`. |
| `purchases` | Verified append-oriented ledger (`invoice_line_id` unique `ON DELETE RESTRICT`), `quantity`, `unit`, `normalized_quantity`, `net_amount_paise`, `normalized_unit_price_paise`, `canonical_unit_key`, `is_comparable`, `exclusion_reason`. |
| `price_alerts` | Idempotent rate alerts (`dedup_key` unique), `alert_type` (`SUPPLIER_GAP`, `HISTORICAL_SPIKE`, `THRESHOLD_CROSSED`), `high_supplier_id`, `low_supplier_id`, `high_unit_price_paise`, `low_unit_price_paise`, `baseline_unit_price_paise`, `price_diff_paise`, `pct_diff`, `status` (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`). |
| `notification_logs` | Persistent delivery queue & audit history (`dedup_key` unique, nullable `alert_id` to support `TEST_NOTIFICATION`), `status` (`PENDING`, `SENT`, `FAILED`, `MOCK_SENT`), `attempt_count`, `max_attempts`, `next_retry_at`, `locked_at`, `sent_at`, sanitized `error_message`. |
| `notification_preferences` | Owner alert rules (`user_id` unique): `telegram_enabled`, `min_price_diff_pct`, `min_price_diff_paise`, `frequency`, `preferred_categories_json`, `quiet_hours_enabled`, `quiet_hours_start`, `quiet_hours_end`, `timezone_name`, `max_alerts_per_day`. |
| `telegram_link_tokens` | Short-lived SHA-256 hashed verification tokens (`token_hash` unique), `expires_at`, `used_at`, `linked_chat_id`. |

---

## 3. Alembic Migration History

| Revision ID | Down Revision | Summary |
| :--- | :--- | :--- |
| `9462e51e1b78` | `None` | Initial V2 schema (`users`, `suppliers`, `products`, `invoices`, `invoice_lines`, `purchases`, `price_alerts`, `notification_logs`) |
| `552179aedbfe` | `9462e51e1b78` | Phase 4 procurement intelligence (`products.normalized_name`, `category`, `uq_products_name_unit`; `purchases.normalized_quantity`, `is_comparable`, `exclusion_reason`) |
| `ced6f2a0b72f` | `552179aedbfe` | Phase 5 notifications & alerts (`notification_preferences`, `telegram_link_tokens`, queue retry/lock columns, alert trigger columns, Telegram link fields on `users`) |

Run migrations from `backend/`:
```bash
alembic upgrade head
```

---

## 4. WAL-Safe Backup & Restore

Because SQLite WAL mode stores uncheckpointed writes in `kiranaiq_v2.db-wal`, copying `.db` files directly while the API is running risks corruption. Use `backend/scripts/backup_db.py`, which calls SQLite's online `Connection.backup()` API and validates `PRAGMA integrity_check`.

### Online Backup
```bash
cd backend
python scripts/backup_db.py backup --source ../data/kiranaiq_v2.db --out-dir ../backups --keep 14
```
Always pair database backups with copies of the invoice image directory (`storage/invoices/`).

### Restore
Stop Uvicorn before restoring:
```bash
cd backend
python scripts/backup_db.py restore --backup ../backups/kiranaiq_v2_<timestamp>.db --target ../data/kiranaiq_v2.db
```
On startup, `app/main.py` automatically clears any stale `SCANNING` or `PENDING` locks left by an interrupted process.
