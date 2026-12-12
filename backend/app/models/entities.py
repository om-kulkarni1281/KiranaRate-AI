"""Normalized SQLAlchemy ORM models for KiranaIQ V2."""

from __future__ import annotations

import enum
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    """Standard UTC created_at and updated_at audit columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )


class InvoiceStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    SCANNING = "SCANNING"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    POSTED = "POSTED"
    REJECTED = "REJECTED"
    SCAN_FAILED = "SCAN_FAILED"


class AlertStatus(str, enum.Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class NotificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    MOCK_SENT = "MOCK_SENT"


class AlertTriggerType(str, enum.Enum):
    SUPPLIER_GAP = "SUPPLIER_GAP"
    HISTORICAL_SPIKE = "HISTORICAL_SPIKE"
    THRESHOLD_CROSSED = "THRESHOLD_CROSSED"


class NotificationFrequency(str, enum.Enum):
    IMMEDIATE = "IMMEDIATE"
    HOURLY_DIGEST = "HOURLY_DIGEST"
    DAILY_DIGEST = "DAILY_DIGEST"


class Store(TimestampMixin, Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )
    telegram_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )

    users: Mapped[List["User"]] = relationship(back_populates="store")


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="ADMIN", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    session_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    telegram_chat_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    telegram_username: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    telegram_linked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    store: Mapped[Optional["Store"]] = relationship(back_populates="users")

    reviewed_invoices: Mapped[List["Invoice"]] = relationship(
        back_populates="reviewer",
        foreign_keys="Invoice.reviewed_by",
    )
    notification_preference: Mapped[Optional["NotificationPreference"]] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    telegram_link_tokens: Mapped[List["TelegramLinkToken"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    password_reset_otps: Mapped[List["PasswordResetOtp"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    credit_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    invoices: Mapped[List["Invoice"]] = relationship(back_populates="supplier")
    purchases: Mapped[List["Purchase"]] = relationship(back_populates="supplier")

    __table_args__ = (
        UniqueConstraint("store_id", "normalized_name", name="uq_suppliers_store_norm_name"),
    )


class Product(TimestampMixin, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    sku_code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    normalized_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    brand: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    pack_size_label: Mapped[str] = mapped_column(String(64), nullable=False)
    pack_value: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    pack_unit: Mapped[str] = mapped_column(String(24), nullable=False)
    canonical_unit_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    invoice_lines: Mapped[List["InvoiceLine"]] = relationship(back_populates="product")
    purchases: Mapped[List["Purchase"]] = relationship(back_populates="product")
    price_alerts: Mapped[List["PriceAlert"]] = relationship(back_populates="product")

    __table_args__ = (
        CheckConstraint("pack_value > 0", name="ck_products_pack_value_positive"),
        UniqueConstraint("store_id", "sku_code", name="uq_products_store_sku"),
        Index(
            "uq_products_name_unit",
            "store_id",
            "normalized_name",
            "canonical_unit_key",
            unique=True,
            sqlite_where=text("normalized_name IS NOT NULL"),
        ),
    )


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    invoice_uid: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="WEB", nullable=False)
    source_ref: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    image_path: Mapped[str] = mapped_column(String(255), nullable=False)
    image_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[InvoiceStatus] = mapped_column(
        SAEnum(InvoiceStatus, native_enum=False, length=24),
        default=InvoiceStatus.QUEUED,
        nullable=False,
    )

    supplier_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
    )
    extracted_supplier_name: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    invoice_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)

    subtotal_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tax_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tax_breakdown_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_ai_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ai_output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    reviewed_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    payment_status: Mapped[str] = mapped_column(
        String(16), default="UNPAID", server_default="UNPAID", nullable=False
    )
    paid_paise: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_note: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    supplier: Mapped[Optional["Supplier"]] = relationship(back_populates="invoices")
    reviewer: Mapped[Optional["User"]] = relationship(
        back_populates="reviewed_invoices",
        foreign_keys=[reviewed_by],
    )
    lines: Mapped[List["InvoiceLine"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLine.line_number",
    )
    purchases: Mapped[List["Purchase"]] = relationship(back_populates="invoice")

    __table_args__ = (
        Index("ix_invoices_status_created", "status", "created_at"),
        Index(
            "uq_invoices_active_sha256",
            "store_id",
            "image_sha256",
            unique=True,
            sqlite_where=text("status != 'REJECTED'"),
        ),
        Index(
            "uq_invoices_posted_supplier_bill",
            "supplier_id",
            "invoice_number",
            "invoice_date",
            unique=True,
            sqlite_where=text(
                "status IN ('APPROVED', 'POSTED') "
                "AND supplier_id IS NOT NULL "
                "AND invoice_number IS NOT NULL "
                "AND invoice_date IS NOT NULL"
            ),
        ),
    )


class InvoiceLine(TimestampMixin, Base):
    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)

    raw_product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_brand: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    raw_pack_size: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    raw_quantity: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3), nullable=True)
    raw_unit: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    raw_rate_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    raw_discount_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    raw_line_total_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    product_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_quantity: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3), nullable=True)
    verified_unit: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    verified_line_total_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    invoice: Mapped["Invoice"] = relationship(back_populates="lines")
    product: Mapped[Optional["Product"]] = relationship(back_populates="invoice_lines")
    purchase: Mapped[Optional["Purchase"]] = relationship(back_populates="invoice_line")

    __table_args__ = (
        Index("uq_invoice_lines_invoice_lineno", "invoice_id", "line_number", unique=True),
        Index("ix_invoice_lines_product", "product_id"),
    )


class Purchase(TimestampMixin, Base):
    __tablename__ = "purchases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invoice_line_id: Mapped[int] = mapped_column(
        ForeignKey("invoice_lines.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    normalized_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    net_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized_unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    canonical_unit_key: Mapped[str] = mapped_column(String(64), nullable=False)
    is_comparable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exclusion_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    invoice: Mapped["Invoice"] = relationship(back_populates="purchases")
    invoice_line: Mapped["InvoiceLine"] = relationship(back_populates="purchase")
    product: Mapped["Product"] = relationship(back_populates="purchases")
    supplier: Mapped["Supplier"] = relationship(back_populates="purchases")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_purchases_quantity_positive"),
        CheckConstraint("normalized_quantity > 0", name="ck_purchases_norm_qty_positive"),
        CheckConstraint("net_amount_paise >= 0", name="ck_purchases_amount_non_negative"),
        CheckConstraint("normalized_unit_price_paise >= 0", name="ck_purchases_unit_price_non_negative"),
        Index("ix_purchases_product_date", "product_id", "purchase_date"),
        Index("ix_purchases_supplier_product", "supplier_id", "product_id"),
    )


class PriceAlert(TimestampMixin, Base):
    __tablename__ = "price_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    alert_type: Mapped[str] = mapped_column(
        String(32),
        default=AlertTriggerType.SUPPLIER_GAP.value,
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    trigger_purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchases.id", ondelete="CASCADE"),
        nullable=False,
    )
    high_supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="CASCADE"),
        nullable=False,
    )
    low_supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="CASCADE"),
        nullable=False,
    )
    canonical_unit_key: Mapped[str] = mapped_column(String(64), default="piece", nullable=False)
    high_unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    low_unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_unit_price_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    price_diff_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    pct_diff: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    high_purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    low_purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[AlertStatus] = mapped_column(
        SAEnum(AlertStatus, native_enum=False, length=24),
        default=AlertStatus.OPEN,
        nullable=False,
    )

    product: Mapped["Product"] = relationship(back_populates="price_alerts")
    trigger_purchase: Mapped["Purchase"] = relationship(foreign_keys=[trigger_purchase_id])
    high_supplier: Mapped["Supplier"] = relationship(foreign_keys=[high_supplier_id])
    low_supplier: Mapped["Supplier"] = relationship(foreign_keys=[low_supplier_id])
    notifications: Mapped[List["NotificationLog"]] = relationship(
        back_populates="alert",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_price_alerts_status_created", "status", "created_at"),
    )


class NotificationLog(TimestampMixin, Base):
    __tablename__ = "notification_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    alert_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("price_alerts.id", ondelete="CASCADE"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(32), default="PRICE_ALERT", nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient: Mapped[str] = mapped_column(String(128), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        SAEnum(NotificationStatus, native_enum=False, length=24),
        default=NotificationStatus.PENDING,
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    external_message_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    payload_preview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    alert: Mapped[Optional["PriceAlert"]] = relationship(back_populates="notifications")

    __table_args__ = (
        Index("ix_notification_logs_alert_status", "alert_id", "status"),
        Index("ix_notification_logs_status_retry", "status", "next_retry_at"),
    )


class NotificationPreference(TimestampMixin, Base):
    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_price_diff_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("2.00"), nullable=False
    )
    min_price_diff_paise: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    frequency: Mapped[str] = mapped_column(
        String(24),
        default=NotificationFrequency.IMMEDIATE.value,
        nullable=False,
    )
    preferred_categories_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    quiet_hours_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quiet_hours_start: Mapped[str] = mapped_column(String(5), default="22:00", nullable=False)
    quiet_hours_end: Mapped[str] = mapped_column(String(5), default="07:00", nullable=False)
    timezone_name: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    max_alerts_per_day: Mapped[int] = mapped_column(Integer, default=10, nullable=False)

    user: Mapped["User"] = relationship(back_populates="notification_preference")


class TelegramLinkToken(TimestampMixin, Base):
    __tablename__ = "telegram_link_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    linked_chat_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    linked_username: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    user: Mapped["User"] = relationship(back_populates="telegram_link_tokens")

    __table_args__ = (
        Index("ix_telegram_link_tokens_user_expires", "user_id", "expires_at"),
    )


class SecurityAuditLog(Base):
    """Append-only audit trail for security-sensitive actions."""

    __tablename__ = "security_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    detail_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class PlatformSetting(Base):
    """Key-value operational configuration managed safely by Super Admin."""

    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )


class ExtractionFeedback(Base):
    """Field-level AI vs human-verified accuracy telemetry recorded on invoice approval."""

    __tablename__ = "extraction_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    supplier_name_normalized: Mapped[Optional[str]] = mapped_column(
        String(160), nullable=True, index=True
    )
    supplier_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invoice_number_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invoice_date_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_amount_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_lines: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    corrected_lines_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accuracy_score_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("100.00"), nullable=False
    )
    corrections_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        nullable=False,
        index=True,
    )


class ObservabilityRollup(Base):
    """Minute-bucketed persistent runtime telemetry surviving container restarts."""

    __tablename__ = "observability_rollups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bucket_ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), unique=True, nullable=False, index=True
    )
    api_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    api_4xx: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    api_5xx: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    api_p50_ms: Mapped[float] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    api_p95_ms: Mapped[float] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    ai_calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_succeeded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_error_categories_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    telegram_polls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    telegram_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    worker_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    worker_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class SubscriptionPlan(Base):
    """Configurable SaaS subscription tiers (Free, Starter, Pro, Enterprise)."""

    __tablename__ = "subscription_plans"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    monthly_invoice_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_staff_users: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    storage_limit_mb: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    advanced_features_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StoreSubscription(Base):
    """Per-shop subscription assignment, custom overrides, and monthly usage tracking."""

    __tablename__ = "store_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    plan_code: Mapped[str] = mapped_column(
        ForeignKey("subscription_plans.code", ondelete="RESTRICT"),
        default="FREE",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE", nullable=False)
    custom_invoice_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    custom_staff_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    custom_storage_limit_mb: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    period_start_ym: Mapped[str] = mapped_column(String(7), nullable=False)
    invoices_used_in_period: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
    )


class SubscriptionPayment(Base):
    """Manual B2B subscription payment and renewal ledger recorded by Super Admin."""

    __tablename__ = "subscription_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    gst_invoice_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    valid_until: Mapped[str] = mapped_column(String(10), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    recorded_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class PasswordResetOtp(Base):
    """Single-use hashed 6-digit OTP records for email-verified password resets."""

    __tablename__ = "password_reset_otps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    otp_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), default="password_reset", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reset_token_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="password_reset_otps")

    __table_args__ = (
        Index("ix_password_reset_otps_user_purpose_created", "user_id", "purpose", "created_at"),
        Index("ix_password_reset_otps_expires_at", "expires_at"),
    )
