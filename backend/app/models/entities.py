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


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="ADMIN", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    telegram_chat_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    reviewed_invoices: Mapped[List["Invoice"]] = relationship(
        back_populates="reviewer",
        foreign_keys="Invoice.reviewed_by",
    )


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    invoices: Mapped[List["Invoice"]] = relationship(back_populates="supplier")
    purchases: Mapped[List["Purchase"]] = relationship(back_populates="supplier")


class Product(TimestampMixin, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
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
        Index(
            "uq_products_name_unit",
            "normalized_name",
            "canonical_unit_key",
            unique=True,
            sqlite_where=text("normalized_name IS NOT NULL"),
        ),
    )


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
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

    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    reviewed_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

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
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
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
    high_unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    low_unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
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
    alert_id: Mapped[int] = mapped_column(
        ForeignKey("price_alerts.id", ondelete="CASCADE"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient: Mapped[str] = mapped_column(String(128), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        SAEnum(NotificationStatus, native_enum=False, length=24),
        default=NotificationStatus.PENDING,
        nullable=False,
    )
    external_message_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    payload_preview: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    alert: Mapped["PriceAlert"] = relationship(back_populates="notifications")

    __table_args__ = (
        Index("ix_notification_logs_alert_status", "alert_id", "status"),
    )
