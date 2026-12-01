# Notifications & Telegram Integration

KiranaIQ V2 connects Phase 4 historical price intelligence to automated **Telegram Bot API** notifications with strict webhook security, configurable preferences, quiet hours, idempotency, and bounded exponential backoff retries.

---

## 1. Telegram Bot Setup & Secure Account Linking

1. Create a bot via `@BotFather` in Telegram and copy the bot token & handle into `.env`:
   ```env
   NOTIFICATION_PROVIDER=telegram
   TELEGRAM_BOT_TOKEN=<your-bot-token>
   TELEGRAM_BOT_USERNAME=<your-bot-handle>
   TELEGRAM_WEBHOOK_SECRET=<random-secret-string>
   ```
2. **Account Linking Flow (`telegram_linking.py`):**
   - In **Settings → Telegram Bot Connection**, click **Generate Linking Token**.
   - Backend invalidates prior unused tokens, creates `KRIQ_<random>`, hashes it with SHA-256 (`telegram_link_tokens.token_hash`), sets a 15-minute expiry (`TELEGRAM_LINK_TTL_MINUTES`), and displays `/start KRIQ_<random>` once.
   - **Webhook Path (Production):** Telegram forwards `/start KRIQ_...` to `POST /api/v1/webhooks/telegram`. The endpoint validates `X-Telegram-Bot-Api-Secret-Token` using constant-time `hmac.compare_digest` (failing closed with `401` if unset or invalid), consumes the token atomically (`used_at` single-use lock), and stores `telegram_chat_id` + `telegram_username` on the owner record.
   - **Local Polling Helper:** Without a public HTTPS webhook URL during local testing, click **Verify Bot Updates** (`POST /api/v1/notifications/telegram/verify-updates`) to inspect `getUpdates` cleanly.
   - Tokens and secrets are never returned by any API endpoint; chat IDs are returned masked (`****3322`), and provider errors redact `bot<id>:<token>`.

---

## 2. Alert Generation Rules (`alert_engine.py`)

When an invoice is approved and posted to `purchases`, `evaluate_price_alerts_for_purchases` checks each newly posted **comparable** purchase (`is_comparable=True`) against verified purchases of identical `(product_id, canonical_unit_key)` within `PRICE_ALERT_LOOKBACK_DAYS`:

1. **`SUPPLIER_GAP`:** Triggered when another supplier shows a rate spread exceeding both owner `min_price_diff_pct` (default `2.00%`) and `min_price_diff_paise` (default `100` paise / ₹1.00).
2. **`HISTORICAL_SPIKE` / `THRESHOLD_CROSSED`:** If no cross-supplier gap applied, checks whether the new purchase rate exceeds the weighted historical average by `>= max(min_pct, 5%)` (`HISTORICAL_SPIKE`) or `>= min_pct` (`THRESHOLD_CROSSED`).
3. **Strict Idempotency:** Deterministic SHA-256 `PriceAlert.dedup_key` guarantees re-evaluation never inserts duplicate alerts.

---

## 3. Preferences, Quiet Hours & Delivery Lifecycle (`notification_service.py`)

Configured in **Settings → Notification Preferences** (`notification_preferences`):
- **Enable/Disable Toggle (`telegram_enabled`)**
- **Minimum Spread (`min_price_diff_pct` & `min_price_diff_paise`)**
- **Frequency (`frequency`):** `IMMEDIATE`, `HOURLY_DIGEST`, or `DAILY_DIGEST` (09:00 local time)
- **Preferred Categories:** Filter Telegram delivery to selected product categories (empty = all categories)
- **Quiet Hours (`quiet_hours_enabled`, `quiet_hours_start`, `quiet_hours_end`):** Evaluated in `Asia/Kolkata` (handles overnight ranges like `22:00` → `07:00`). Alerts queued or retried during quiet hours defer cleanly (`next_retry_at = end of quiet window`) rather than dropping or disturbing the owner.
- **Daily Cap (`max_alerts_per_day`)**

### Reliable Delivery & Recovery
- `NotificationLog` tracks `PENDING`, `SENT`, `FAILED` (`MOCK_SENT` enum retained cleanly), `attempt_count`, `max_attempts` (default `4`), `next_retry_at`, and `locked_at`.
- Concurrent workers claim rows via `locked_at`; HTTP delivery runs outside DB transactions.
- Transient failures (`429`, `5xx`, timeouts) schedule bounded exponential backoff: `min(3600s, 30s * 2^(attempt - 1))`.
- Non-retryable failures (`400`/`401`/`403`/`404`) transition directly to `FAILED`.
- On startup, `recover_interrupted_notifications` clears stale `locked_at` flags on `PENDING` logs without ever resending `SENT` logs.
- Operators can inspect full delivery history and trigger manual retries on non-sent logs in **Alerts → Notification History**.

---

## 4. Extensibility (Future WhatsApp Channel)

`NotificationProvider` in `backend/app/providers/notifications/base.py` exposes a channel-agnostic `send_message(NotificationMessage) -> NotificationSendResult` contract. Adding WhatsApp Business Cloud API later requires implementing `WhatsAppNotificationProvider(NotificationProvider)` without rewriting alert generation, preferences, deduplication, or retry logic (deferred pending cost approval).
