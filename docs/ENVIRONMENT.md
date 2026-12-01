# Environment Variables Reference

All runtime settings are loaded by Pydantic Settings (`backend/app/core/config.py`) from `.env` at the project root (or process environment variables, case-insensitive).

---

## Complete Variable Matrix

| Variable | Default | Required (Prod) | Description |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | `development` | Yes (`production`) | Runtime mode. Setting `production` marks the HTTP-only session cookie `Secure` (HTTPS required). |
| `APP_DEBUG` | `false` | No | Enables debug flags (`false` recommended in production). |
| `SECRET_KEY` | Random ephemeral on boot | **Yes** | Signs `kiranaiq_v2_session` cookies via `SessionMiddleware`. Must be a persistent random string in `.env` so sessions survive restarts. |
| `V2_DATABASE_URL` | `sqlite:///./data/kiranaiq_v2.db` | Yes | SQLAlchemy DB URL. Defaults to isolated V2 SQLite database under `data/`. |
| `V2_STORAGE_DIR` | `./storage/invoices` | Yes | Local vault path where validated invoice images (`INV-YYYYMMDD-XXXXXXXX.jpg/png`) are stored. |
| `MAX_UPLOAD_SIZE_MB` | `5` | No | Maximum uploaded invoice image byte size in megabytes. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Yes | Comma-separated or JSON list of allowed frontend origins (`allow_credentials=True`). |
| `AI_PROVIDER` | `mock` | Yes (`gemini` for live AI) | Invoice extractor adapter: `"mock"` (offline test data) or `"gemini"` (live Google Gemini API). |
| `GEMINI_API_KEY` | `""` | Required if `AI_PROVIDER=gemini` | Google AI Studio / Gemini API key. Never expose to frontend. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | No | Gemini Flash model identifier passed to `google-genai`. |
| `GEMINI_TIMEOUT_SECONDS` | `30` | No | HTTP timeout for Gemini extraction calls (converted to ms in `types.HttpOptions`). |
| `NOTIFICATION_PROVIDER` | `mock` | Yes (`telegram` for live alerts) | Notification adapter: `"mock"` (in-memory logs) or `"telegram"` (Telegram Bot API). |
| `TELEGRAM_BOT_TOKEN` | `""` | Required if `NOTIFICATION_PROVIDER=telegram` | Secret Telegram Bot API token from `@BotFather`. Redacted from logs and never exposed in API responses. |
| `TELEGRAM_BOT_USERNAME` | `""` | Recommended | Public bot `@handle` (without `@`) shown in Settings link command instructions. |
| `TELEGRAM_CHAT_ID` | `""` | No | Optional fallback config field; owner linking primarily populates `users.telegram_chat_id` securely via `/start <token>`. |
| `TELEGRAM_WEBHOOK_SECRET` | `""` | **Yes** if using webhook | Random secret sent by Telegram in `X-Telegram-Bot-Api-Secret-Token`. Webhook endpoint fails closed (`401`) if unset or mismatched. |
| `TELEGRAM_TIMEOUT_SECONDS` | `10` | No | Timeout (seconds, min `2`) for Telegram Bot HTTP API requests. |
| `TELEGRAM_LINK_TTL_MINUTES` | `15` | No | Lifetime (minutes) of single-use `/start KRIQ_...` Telegram verification tokens. |
| `PRICE_ALERT_LOOKBACK_DAYS` | `30` | No | Default lookback window (days) used by Price Intelligence comparisons and alert evaluation. |
| `PRICE_ALERT_MIN_GAP_PCT` | `2.0` | No | Default minimum percentage price gap threshold for meaningful differences / default owner preferences. |
| `PRICE_ALERT_MIN_GAP_PAISE` | `100` | No | Default minimum absolute gap in integer paise (`100` = ₹1.00). |
| `SESSION_MAX_AGE_SECONDS` | `604800` | No | Cookie session lifetime in seconds (default `7 days`). |
| `RATE_LIMIT_ENABLED` | `true` | No (`true` in prod) | Enables sliding-window per-IP throttling on auth, uploads, and Telegram actions. |
| `RATE_LIMIT_AUTH_PER_MINUTE` | `15` | No | Max requests per IP per minute for `/auth/setup` and `/auth/login`. |
| `RATE_LIMIT_API_PER_MINUTE` | `120` | No | Max requests per IP per minute for protected upload endpoints. |

---

## Security Practices

- Never commit `.env` (already excluded by `.gitignore`).
- Always rotate `SECRET_KEY`, `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_WEBHOOK_SECRET` if leaked.
- Generate secrets cleanly:
  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
