"""Abstract notification provider interface and shared message DTOs."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

_TOKEN_SCRUB_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


def sanitize_notification_error(message: str) -> str:
    """Redact bot tokens and bound error message length before storage or API return."""
    cleaned = _TOKEN_SCRUB_RE.sub("bot[redacted]", message or "Notification delivery failed.")
    return cleaned[:400]


@dataclass(frozen=True)
class NotificationMessage:
    """Channel-agnostic outbound notification payload."""

    recipient: str
    text: str
    dedup_key: str
    parse_mode: str = "HTML"


@dataclass(frozen=True)
class NotificationSendResult:
    """Result returned by a notification provider send attempt."""

    external_message_id: Optional[str] = None
    provider_label: str = "unknown"


@dataclass(frozen=True)
class TelegramUpdateEvent:
    """Sanitized incoming Telegram message update used for account linking and photo intake."""

    update_id: int
    chat_id: str
    username: Optional[str]
    text: str
    photo_file_id: Optional[str] = None
    document_file_id: Optional[str] = None
    document_mime_type: Optional[str] = None
    has_unsupported_attachment: bool = False


class NotificationError(Exception):
    """Explicit failure raised by notification providers with retryability metadata."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(sanitize_notification_error(message))
        self.retryable = retryable


class NotificationProvider(ABC):
    """Extensible delivery contract (Telegram primary; WhatsApp/future channels implement this)."""

    channel: str

    @abstractmethod
    def send_message(self, message: NotificationMessage) -> NotificationSendResult:
        """Deliver a single notification message or raise NotificationError."""

    def get_bot_username(self) -> Optional[str]:
        """Optional provider metadata hook without exposing credentials."""
        return None
