"""Pydantic schemas for Phase 5 alerts, notification preferences, Telegram linking, and logs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.models import AlertStatus, NotificationFrequency, NotificationStatus


class NotificationLogBriefOut(BaseModel):
    id: int
    status: NotificationStatus
    attempt_count: int
    sent_at: Optional[datetime] = None
    error_message: Optional[str] = None


class PriceAlertOut(BaseModel):
    id: int
    alert_type: str
    product_id: int
    product_name: str
    sku_code: str
    pack_size_label: str
    category: Optional[str] = None
    canonical_unit_key: str
    high_supplier_id: int
    high_supplier_name: str
    low_supplier_id: int
    low_supplier_name: str
    high_unit_price_paise: int
    low_unit_price_paise: int
    baseline_unit_price_paise: Optional[int] = None
    price_diff_paise: int
    pct_diff: Decimal
    high_purchase_date: date
    low_purchase_date: date
    explanation: str
    status: AlertStatus
    created_at: datetime
    latest_notification: Optional[NotificationLogBriefOut] = None


class PriceAlertListResponse(BaseModel):
    items: List[PriceAlertOut]
    total: int
    status_counts: dict[str, int]
    disclaimer: str


class UpdateAlertStatusRequest(BaseModel):
    status: AlertStatus


class NotificationLogOut(BaseModel):
    id: int
    alert_id: Optional[int] = None
    event_type: str
    channel: str
    recipient_masked: str
    status: NotificationStatus
    attempt_count: int
    max_attempts: int
    next_retry_at: Optional[datetime] = None
    last_attempt_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    external_message_id: Optional[str] = None
    payload_preview: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime


class NotificationLogListResponse(BaseModel):
    items: List[NotificationLogOut]
    total: int
    status_counts: dict[str, int]


class NotificationPreferenceOut(BaseModel):
    telegram_enabled: bool
    min_price_diff_pct: Decimal
    min_price_diff_paise: int
    frequency: NotificationFrequency
    preferred_categories: List[str]
    quiet_hours_enabled: bool
    quiet_hours_start: str
    quiet_hours_end: str
    timezone_name: str
    max_alerts_per_day: int
    telegram_connected: bool
    telegram_username: Optional[str] = None
    telegram_chat_masked: Optional[str] = None
    telegram_linked_at: Optional[datetime] = None
    notification_provider: str
    bot_token_configured: bool
    webhook_secret_configured: bool
    bot_username: Optional[str] = None
    available_categories: List[str]
    show_telegram_onboarding_modal: bool = False
    telegram_onboarding_deferred: bool = False


class NotificationPreferenceUpdateRequest(BaseModel):
    telegram_enabled: bool = True
    min_price_diff_pct: Decimal = Field(default=Decimal("2.00"), ge=Decimal("0.10"), le=Decimal("100.00"))
    min_price_diff_paise: int = Field(default=100, ge=0, le=10000000)
    frequency: NotificationFrequency = NotificationFrequency.IMMEDIATE
    preferred_categories: List[str] = Field(default_factory=list)
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = Field(default="22:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str = Field(default="07:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    max_alerts_per_day: int = Field(default=10, ge=1, le=100)

    @field_validator("preferred_categories")
    @classmethod
    def _clean_categories(cls, values: List[str]) -> List[str]:
        seen: set[str] = set()
        cleaned: List[str] = []
        for item in values:
            txt = item.strip()
            if txt and txt.lower() not in seen:
                seen.add(txt.lower())
                cleaned.append(txt[:80])
        return cleaned


class TelegramLinkTokenResponse(BaseModel):
    verification_token: str
    start_command: str
    expires_at: datetime
    bot_username: Optional[str] = None
    deep_link_url: Optional[str] = None


class TelegramVerifyUpdatesResponse(BaseModel):
    linked: bool
    telegram_username: Optional[str] = None
    telegram_chat_masked: Optional[str] = None
    message: str


class TestNotificationResponse(BaseModel):
    log: NotificationLogOut
    delivered: bool
    message: str
