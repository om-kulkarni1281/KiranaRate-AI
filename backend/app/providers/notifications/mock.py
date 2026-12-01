"""Deterministic in-memory mock notification provider for dev & automated tests."""

from __future__ import annotations

from collections import deque
from typing import Deque, List, Optional

from app.providers.notifications.base import (
    NotificationError,
    NotificationMessage,
    NotificationProvider,
    NotificationSendResult,
)


class MockNotificationProvider(NotificationProvider):
    """Captures outbound messages in memory and can script failures for retry testing."""

    channel = "telegram"

    def __init__(self, *, bot_username: str = "KiranaIQMockBot") -> None:
        self._bot_username = bot_username
        self.sent_messages: List[NotificationMessage] = []
        self._scripted_errors: Deque[NotificationError] = deque()
        self._seq = 0

    def enqueue_error(self, error: NotificationError) -> None:
        """Schedule an error for the next send_message call (test helper)."""
        self._scripted_errors.append(error)

    def send_message(self, message: NotificationMessage) -> NotificationSendResult:
        if self._scripted_errors:
            raise self._scripted_errors.popleft()

        self._seq += 1
        self.sent_messages.append(message)
        return NotificationSendResult(
            external_message_id=f"mock-tg-{self._seq}",
            provider_label="mock",
        )

    def get_bot_username(self) -> Optional[str]:
        return self._bot_username
