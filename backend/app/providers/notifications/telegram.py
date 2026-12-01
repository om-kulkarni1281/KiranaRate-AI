"""Official Telegram Bot API notification provider using httpx."""

from __future__ import annotations

import logging
from typing import List, Optional

import httpx

from app.providers.notifications.base import (
    NotificationError,
    NotificationMessage,
    NotificationProvider,
    NotificationSendResult,
    TelegramUpdateEvent,
    sanitize_notification_error,
)

logger = logging.getLogger(__name__)


class TelegramNotificationProvider(NotificationProvider):
    """Calls Telegram Bot HTTP API with strict timeouts and token redaction."""

    channel = "telegram"
    _api_base = "https://api.telegram.org"

    def __init__(self, *, bot_token: str, timeout_seconds: int = 10) -> None:
        self._bot_token = bot_token.strip()
        self._timeout_seconds = max(2, int(timeout_seconds))

    def _endpoint(self, method: str) -> str:
        return f"{self._api_base}/bot{self._bot_token}/{method}"

    def _require_token(self) -> None:
        if not self._bot_token:
            raise NotificationError(
                "Telegram bot token is not configured in server environment.",
                retryable=False,
            )

    def send_message(self, message: NotificationMessage) -> NotificationSendResult:
        self._require_token()
        payload = {
            "chat_id": message.recipient,
            "text": message.text,
            "parse_mode": message.parse_mode,
            "disable_web_page_preview": True,
        }
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.post(self._endpoint("sendMessage"), json=payload)
        except httpx.TimeoutException as exc:
            raise NotificationError("Telegram API request timed out.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise NotificationError(
                f"Telegram API network error: {sanitize_notification_error(str(exc))}",
                retryable=True,
            ) from exc

        if response.status_code == 429 or response.status_code >= 500:
            raise NotificationError(
                f"Telegram API transient error (HTTP {response.status_code}).",
                retryable=True,
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise NotificationError(
                f"Telegram API returned invalid JSON (HTTP {response.status_code}).",
                retryable=response.status_code >= 500,
            ) from exc

        if response.status_code >= 400 or not body.get("ok"):
            desc = sanitize_notification_error(str(body.get("description") or f"HTTP {response.status_code}"))
            retryable = response.status_code in (429, 500, 502, 503, 504)
            raise NotificationError(f"Telegram API rejected message: {desc}", retryable=retryable)

        result = body.get("result") or {}
        msg_id = result.get("message_id")
        return NotificationSendResult(
            external_message_id=f"tg:{msg_id}" if msg_id is not None else "tg:ok",
            provider_label="telegram",
        )

    def get_bot_username(self) -> Optional[str]:
        if not self._bot_token:
            return None
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.get(self._endpoint("getMe"))
            if response.status_code != 200:
                return None
            body = response.json()
            if not body.get("ok"):
                return None
            username = (body.get("result") or {}).get("username")
            return str(username) if username else None
        except Exception as exc:
            logger.debug("Telegram getMe lookup skipped: %s", sanitize_notification_error(str(exc)))
            return None

    def fetch_recent_start_updates(self, *, limit: int = 20) -> List[TelegramUpdateEvent]:
        """Optional local-dev helper to inspect recent /start commands via Telegram getUpdates."""
        self._require_token()
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.get(
                    self._endpoint("getUpdates"),
                    params={"limit": min(50, max(1, limit)), "allowed_updates": '["message"]'},
                )
        except httpx.TimeoutException as exc:
            raise NotificationError("Telegram getUpdates timed out.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise NotificationError(
                f"Telegram getUpdates network error: {sanitize_notification_error(str(exc))}",
                retryable=True,
            ) from exc

        if response.status_code >= 400:
            raise NotificationError(
                f"Telegram getUpdates failed (HTTP {response.status_code}).",
                retryable=response.status_code >= 500,
            )

        body = response.json()
        if not body.get("ok"):
            raise NotificationError(
                sanitize_notification_error(str(body.get("description") or "getUpdates failed.")),
                retryable=False,
            )

        events: List[TelegramUpdateEvent] = []
        for item in body.get("result") or []:
            msg = item.get("message") or {}
            chat = msg.get("chat") or {}
            text = str(msg.get("text") or "").strip()
            chat_id = chat.get("id")
            if chat_id is None or not text:
                continue
            username = chat.get("username") or (msg.get("from") or {}).get("username")
            events.append(
                TelegramUpdateEvent(
                    update_id=int(item.get("update_id") or 0),
                    chat_id=str(chat_id),
                    username=str(username) if username else None,
                    text=text,
                )
            )
        return events
