"""Official Telegram Bot API notification provider using httpx."""

from __future__ import annotations

import logging
import threading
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
        self._poll_lock = threading.Lock()
        self._next_update_offset: Optional[int] = None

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
        """Poll recent /start commands via Telegram getUpdates with single-consumer lock & offset."""
        self._require_token()
        with self._poll_lock:
            params: dict[str, object] = {
                "limit": min(50, max(1, limit)),
                "allowed_updates": '["message"]',
            }
            if self._next_update_offset is not None:
                params["offset"] = self._next_update_offset
            try:
                with httpx.Client(timeout=self._timeout_seconds) as client:
                    response = client.get(
                        self._endpoint("getUpdates"),
                        params=params,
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

            raw_items = body.get("result") or []
            max_update_id: Optional[int] = None
            events: List[TelegramUpdateEvent] = []
            for item in raw_items:
                uid = int(item.get("update_id") or 0)
                if uid > 0 and (max_update_id is None or uid > max_update_id):
                    max_update_id = uid
                msg = item.get("message") or {}
                chat = msg.get("chat") or {}
                text = str(msg.get("text") or msg.get("caption") or "").strip()
                chat_id = chat.get("id")
                photos = msg.get("photo") or []
                photo_file_id = str(photos[-1].get("file_id")) if photos and isinstance(photos[-1], dict) and photos[-1].get("file_id") else None
                doc = msg.get("document") or {}
                doc_mime = str(doc.get("mime_type") or "").lower() if isinstance(doc, dict) else ""
                has_doc = isinstance(doc, dict) and bool(doc.get("file_id"))
                doc_supported = has_doc and doc_mime in (
                    "image/jpeg",
                    "image/png",
                    "image/webp",
                    "application/pdf",
                )
                doc_file_id = str(doc.get("file_id")) if doc_supported else None
                has_unsupported_attachment = (has_doc and not doc_supported) or any(
                    bool(msg.get(k)) for k in ("audio", "voice", "video", "video_note", "sticker")
                )
                if chat_id is None or (
                    not text and not photo_file_id and not doc_file_id and not has_unsupported_attachment
                ):
                    continue
                username = chat.get("username") or (msg.get("from") or {}).get("username")
                events.append(
                    TelegramUpdateEvent(
                        update_id=uid,
                        chat_id=str(chat_id),
                        username=str(username) if username else None,
                        text=text,
                        photo_file_id=photo_file_id,
                        document_file_id=doc_file_id,
                        document_mime_type=doc_mime or None,
                        has_unsupported_attachment=has_unsupported_attachment,
                    )
                )
            if max_update_id is not None:
                self._next_update_offset = max_update_id + 1
            return events

    def download_file_bytes(
        self,
        file_id: str,
        *,
        max_bytes: int = 10 * 1024 * 1024,
        fallback_mime_type: Optional[str] = None,
    ) -> tuple[bytes, str]:
        """Resolve a Telegram file_id via getFile and download raw bytes safely."""
        self._require_token()
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                meta_resp = client.get(self._endpoint("getFile"), params={"file_id": file_id})
                if meta_resp.status_code >= 400:
                    raise NotificationError(
                        f"Telegram getFile failed (HTTP {meta_resp.status_code}).",
                        retryable=meta_resp.status_code >= 500,
                    )
                meta_body = meta_resp.json()
                if not meta_body.get("ok"):
                    raise NotificationError(
                        sanitize_notification_error(str(meta_body.get("description") or "getFile failed.")),
                        retryable=False,
                    )
                file_info = meta_body.get("result") or {}
                file_path = str(file_info.get("file_path") or "").lstrip("/")
                file_size = int(file_info.get("file_size") or 0)
                if not file_path:
                    raise NotificationError("Telegram getFile returned no file_path.", retryable=False)
                if file_size > max_bytes:
                    raise NotificationError("Telegram file exceeds maximum upload size limit.", retryable=False)

                download_url = f"{self._api_base}/file/bot{self._bot_token}/{file_path}"
                dl_resp = client.get(download_url)
                if dl_resp.status_code >= 400:
                    raise NotificationError(
                        f"Telegram file download failed (HTTP {dl_resp.status_code}).",
                        retryable=dl_resp.status_code >= 500,
                    )
                raw_bytes = dl_resp.content
                if len(raw_bytes) > max_bytes:
                    raise NotificationError("Telegram file exceeds maximum upload size limit.", retryable=False)
        except httpx.TimeoutException as exc:
            raise NotificationError("Telegram file download timed out.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise NotificationError(
                f"Telegram file download network error: {sanitize_notification_error(str(exc))}",
                retryable=True,
            ) from exc

        lower_path = file_path.lower()
        if lower_path.endswith(".png"):
            mime_type = "image/png"
        elif lower_path.endswith(".webp"):
            mime_type = "image/webp"
        elif lower_path.endswith(".pdf"):
            mime_type = "application/pdf"
        elif fallback_mime_type in ("image/jpeg", "image/png", "image/webp", "application/pdf"):
            mime_type = fallback_mime_type
        else:
            mime_type = "image/jpeg"
        return raw_bytes, mime_type
