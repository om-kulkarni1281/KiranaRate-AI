# API Reference

All routes except `/health`, `/ready`, `/api/v1/auth/status`, `/api/v1/auth/setup`, `/api/v1/auth/login`, and `/api/v1/webhooks/telegram` require an authenticated session cookie (`kiranaiq_v2_session`).  
All mutating routes (`POST`, `PUT`, `PATCH`, `DELETE`, except `/api/v1/webhooks/telegram`) require a matching `X-CSRF-Token` header.

---

## 1. Health & Readiness

### `GET /health`
Returns service status and configured provider adapters (no secrets).
```json
{
  "status": "ok",
  "app": "KiranaIQ V2",
  "environment": "development",
  "database": "connected",
  "ai_provider": "mock",
  "notification_provider": "mock",
  "timestamp": "2026-12-01T14:00:00Z"
}
```

### `GET /ready`
Executes `SELECT 1` against SQLite. Returns HTTP `200` when connected or HTTP `503` when degraded.

---

## 2. Authentication (`/api/v1/auth`)

| Method | Path | CSRF | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/auth/status` | No | Returns `{ needs_setup, authenticated, user, csrf_token }`. |
| `POST` | `/api/v1/auth/setup` | Yes | Creates initial `ADMIN` when `users` is empty (`201`). Returns `403` once setup is complete. |
| `POST` | `/api/v1/auth/login` | Yes | Authenticates username or email + password; triggers `429` lockout after 5 consecutive failures. |
| `POST` | `/api/v1/auth/logout` | Yes | Clears session cookie and rotates CSRF token. |
| `GET` | `/api/v1/auth/me` | No | Returns authenticated `UserOut`. |

**Example `POST /api/v1/auth/login` Request & Response:**
```json
// Request
{ "identifier": "owner", "password": "Password123" }

// Response (200 OK)
{
  "needs_setup": false,
  "authenticated": true,
  "user": {
    "id": 1,
    "username": "owner",
    "email": "owner@store.in",
    "role": "ADMIN",
    "is_active": true,
    "created_at": "2026-12-01T10:00:00Z"
  },
  "csrf_token": "<rotated-csrf-token>"
}
```

---

## 3. Invoices & Review (`/api/v1/invoices`)

| Method | Path | CSRF | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/invoices` | No | Paginated invoice list (`status`, `supplier_id`, `search`, `limit`, `offset`) + `status_counts`. |
| `POST` | `/api/v1/invoices/upload` | Yes | Multipart `file` JPEG/PNG upload; validates size, pixel bounds, SHA-256 (`409` dup) and queues background AI scan (`201`). |
| `GET` | `/api/v1/invoices/{invoice_id}` | No | Full invoice detail + extracted/verified lines + SKU match suggestions. |
| `GET` | `/api/v1/invoices/{invoice_id}/image` | No | Streams stored invoice image with `X-Content-Type-Options: nosniff`. |
| `POST` | `/api/v1/invoices/{invoice_id}/rescan` | Yes | Re-queues `SCAN_FAILED` or `PENDING_REVIEW` invoice for AI extraction. |
| `PUT` | `/api/v1/invoices/{invoice_id}/review` | Yes | Saves human draft edits on `PENDING_REVIEW` invoice without posting. |
| `POST` | `/api/v1/invoices/{invoice_id}/approve` | Yes | Atomically approves invoice and posts `purchases` inside one DB transaction; triggers post-commit alert evaluation. |
| `POST` | `/api/v1/invoices/{invoice_id}/reject` | Yes | Rejects invoice with `{ "reason": "..." }` (frees SHA-256 hash for re-upload). |

**Example `POST /api/v1/invoices/{invoice_id}/approve` Request:**
```json
{
  "supplier_id": 1,
  "invoice_number": "INV-2026-101",
  "invoice_date": "2026-12-01",
  "subtotal_paise": 46000,
  "tax_paise": 0,
  "total_paise": 46000,
  "lines": [
    {
      "id": 1,
      "line_number": 1,
      "product_id": 1,
      "verified_quantity": "10",
      "verified_unit": "kg",
      "verified_line_total_paise": 46000,
      "is_verified": true
    }
  ]
}
```

---

## 4. Catalog — Products & Suppliers (`/api/v1/products`, `/api/v1/suppliers`)

| Method | Path | CSRF | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/products` | No | List products (`search`, `category`, `active_only`) with purchase count, latest rate, and mapped raw names. |
| `POST` | `/api/v1/products` | Yes | Create canonical SKU; prevents duplicate `(normalized_name, canonical_unit_key)` (`409`). |
| `PATCH` | `/api/v1/products/{product_id}` | Yes | Edit product metadata (blocks canonical unit change after purchases exist: `409`). |
| `GET` | `/api/v1/products/unmapped-lines` | No | List extracted `invoice_lines` awaiting SKU mapping. |
| `POST` | `/api/v1/products/{product_id}/map-lines` | Yes | Map `{ "line_ids": [1, 2] }` to canonical product. |
| `GET` | `/api/v1/suppliers` | No | List suppliers (`search`, `active_only`) with verified invoice/purchase counts & spend. |
| `POST` | `/api/v1/suppliers` | Yes | Create supplier (`normalized_name` deduplicated). |
| `GET` | `/api/v1/suppliers/{supplier_id}` | No | Supplier profile, stats, recent invoices, and recent verified purchases. |
| `PATCH` | `/api/v1/suppliers/{supplier_id}` | Yes | Update supplier details or active flag. |

---

## 5. Verified Purchase Ledger (`/api/v1/purchases`)

| Method | Path | CSRF | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/purchases` | No | SQL-paginated verified ledger (`product_id`, `supplier_id`, `search`, `date_from`, `date_to`, `comparable_only`, `sort_by`, `sort_dir`, `limit`, `offset`) + `total_net_amount_paise`. |
| `GET` | `/api/v1/purchases/export/csv` | No | Streams formula-neutralized CSV matching active filters (`text/csv`). |

---

## 6. Price Intelligence & Dashboard (`/api/v1/intelligence`, `/api/v1/dashboard`)

| Method | Path | CSRF | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/intelligence/products` | No | Historical multi-supplier comparisons (`lookback_days`, `min_gap_pct`, `search`), exclusion counts, and disclaimer. |
| `GET` | `/api/v1/intelligence/products/{product_id}` | No | Per-supplier rate summary, Recharts trend points, and excluded bulk-container records. |
| `GET` | `/api/v1/dashboard/overview` | No | 30-day verified KPIs, spend trend, top supplier insights, and meaningful rate differences. |

---

## 7. Alerts, Notification Logs, Preferences & Telegram Webhook

| Method | Path | Auth / Header | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/alerts` | Session | Paginated `PriceAlert` list (`status`: `OPEN`, `ACKNOWLEDGED`, `RESOLVED`, `ALL`). |
| `PATCH` | `/api/v1/alerts/{alert_id}/status` | Session + CSRF | Transition alert status (`{ "status": "ACKNOWLEDGED" }`). |
| `GET` | `/api/v1/notifications/logs` | Session | Paginated delivery queue & audit history (`status`: `PENDING`, `SENT`, `FAILED`, `ALL`). |
| `POST` | `/api/v1/notifications/logs/{log_id}/retry` | Session + CSRF | Reset non-sent log to `PENDING` and schedule immediate retry (`409` if already `SENT`). |
| `GET` | `/api/v1/notifications/preferences` | Session | Owner alert preferences + safe Telegram connection booleans (no tokens exposed). |
| `PUT` | `/api/v1/notifications/preferences` | Session + CSRF | Save thresholds, frequency, category filters, IST quiet hours, and daily cap. |
| `POST` | `/api/v1/notifications/telegram/link-token` | Session + CSRF | Issue expiring single-use `/start KRIQ_...` linking command. |
| `POST` | `/api/v1/notifications/telegram/verify-updates` | Session + CSRF | Poll Telegram `getUpdates` for local setups without public webhooks. |
| `DELETE` | `/api/v1/notifications/telegram/link` | Session + CSRF | Unlink connected Telegram chat. |
| `POST` | `/api/v1/notifications/test` | Session + CSRF | Deliver immediate test notification (`400` if Telegram is not linked). |
| `POST` | `/api/v1/webhooks/telegram` | `X-Telegram-Bot-Api-Secret-Token` | Fail-closed (`401`) Telegram webhook handler processing `/start <token>`. |
