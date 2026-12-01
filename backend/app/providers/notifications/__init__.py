"""Notification provider exports and factory."""

from __future__ import annotations

from app.core.config import Settings
from app.providers.notifications.base import (
    NotificationError,
    NotificationMessage,
    NotificationProvider,
    NotificationSendResult,
    TelegramUpdateEvent,
    sanitize_notification_error,
)
from app.providers.notifications.mock import MockNotificationProvider
from app.providers.notifications.telegram import TelegramNotificationProvider


def build_notification_provider(settings: Settings) -> NotificationProvider:
    """Instantiate live Telegram provider or mock provider from environment config."""
    if settings.notification_provider.lower() == "telegram":
        return TelegramNotificationProvider(
            bot_token=settings.telegram_bot_token,
            timeout_seconds=settings.telegram_timeout_seconds,
        )
    return MockNotificationProvider(
        bot_username=settings.telegram_bot_username.strip() or "KiranaIQMockBot"
    )


__all__ = [
    "MockNotificationProvider",
    "NotificationError",
    "NotificationMessage",
    "NotificationProvider",
    "NotificationSendResult",
    "TelegramNotificationProvider",
    "TelegramUpdateEvent",
    "build_notification_provider",
    "sanitize_notification_error",
]
