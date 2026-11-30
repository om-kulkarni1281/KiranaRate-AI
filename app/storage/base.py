"""
app/storage/base.py
===================
Abstract base class defining the full CRUD contract for all domain entities.

Every concrete storage backend (SQLite, Google Sheets, etc.) must subclass
``BaseStore`` and implement every abstract method.  The interface is intentionally
narrow — no ORM, no query builder — so it stays easy to implement and test.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Optional

from app.models import (
    Alert,
    Bill,
    BillStatus,
    Product,
    Purchase,
    ReviewLine,
    Shop,
    StaffInvite,
    Supplier,
    User,
    UserRole,
)

DEFAULT_SHOP_ID = "shop_default"


class BaseStore(ABC):
    """
    Abstract storage interface for the AI Bill Scanner.

    All methods that return a single entity return ``None`` when the record
    does not exist.  Methods that return a list always return a (possibly
    empty) list — never ``None``.

    Implementations must be thread-safe; the FastAPI server runs in a
    multi-threaded context.
    """

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @abstractmethod
    def create_tables(self) -> None:
        """
        Create all required tables / sheets / collections if they do not
        already exist.  Safe to call on every application startup.
        """

    @abstractmethod
    def seed_demo_data(self, shop_id: str = DEFAULT_SHOP_ID) -> None:
        """
        Insert a minimal set of demo suppliers and products for a shop so the
        workspace is immediately usable after registration.
        Records that already exist (by primary key) must not be overwritten.
        """

    def close(self) -> None:
        """Release any database connections or open file handles."""
        pass

    # ------------------------------------------------------------------
    # Shops & Multi-Tenant Workspaces
    # ------------------------------------------------------------------

    def create_shop(self, shop: Shop) -> None:
        """Persist a new Shop workspace record."""
        pass

    def get_shop(self, shop_id: str) -> Optional[Shop]:
        """Return Shop by shop_id, or None if not found."""
        return None

    def update_shop(self, shop_id: str, **fields) -> None:
        """Update fields on an existing Shop record."""
        pass

    def list_shops(self) -> list[Shop]:
        """Return all registered shops."""
        return []

    def count_shops(self) -> int:
        """Return total count of registered shops."""
        return 0

    # ------------------------------------------------------------------
    # Staff Invitations
    # ------------------------------------------------------------------

    def create_staff_invite(self, invite: StaffInvite) -> None:
        """Create and persist a staff invitation."""
        pass

    def get_staff_invite(self, token: str) -> Optional[StaffInvite]:
        """Return StaffInvite by unique invitation token, or None."""
        return None

    def list_staff_invites(self, shop_id: str) -> list[StaffInvite]:
        """Return all pending staff invitations for a shop."""
        return []

    def revoke_staff_invite(self, invite_id: str, shop_id: str) -> None:
        """Revoke a staff invite."""
        pass

    def consume_staff_invite(self, token: str) -> Optional[StaffInvite]:
        """Mark invite as accepted and return it if valid."""
        return None

    # ------------------------------------------------------------------
    # Bills
    # ------------------------------------------------------------------

    @abstractmethod
    def insert_bill(self, bill: Bill) -> None:
        """Persist a new Bill record.  Raises if ``bill_id`` already exists."""

    @abstractmethod
    def get_bill(self, bill_id: str, shop_id: Optional[str] = None) -> Optional[Bill]:
        """Return the Bill with the given ``bill_id`` (and optional ``shop_id``), or ``None``."""

    @abstractmethod
    def update_bill(self, bill_id: str, **fields) -> None:
        """
        Update arbitrary fields on an existing Bill.

        Only the keyword arguments supplied are written; all other fields
        are left unchanged.  Raises if ``bill_id`` does not exist.
        """

    @abstractmethod
    def list_bills(
        self,
        status: Optional[BillStatus] = None,
        shop_id: Optional[str] = None,
    ) -> list[Bill]:
        """
        Return all bills, optionally filtered by ``status`` and ``shop_id``.
        Results are ordered by ``received_at`` ascending (oldest first).
        """

    @abstractmethod
    def get_oldest_queued_bill(self, shop_id: Optional[str] = None) -> Optional[Bill]:
        """
        Return the oldest bill (by ``received_at``) whose status is QUEUED,
        or ``None`` if none exist.
        """

    @abstractmethod
    def get_oldest_approved_bill(self, shop_id: Optional[str] = None) -> Optional[Bill]:
        """
        Return the oldest bill (by ``received_at``) whose status is APPROVED,
        or ``None`` if none exist.
        """

    # ------------------------------------------------------------------
    # ReviewLines
    # ------------------------------------------------------------------

    @abstractmethod
    def insert_review_line(self, line: ReviewLine) -> None:
        """Persist a new ReviewLine.  Raises if ``review_id`` already exists."""

    @abstractmethod
    def get_review_lines(self, bill_id: str) -> list[ReviewLine]:
        """
        Return all ReviewLines for the given ``bill_id``,
        ordered by ``line_no`` ascending.
        """

    @abstractmethod
    def update_review_line(self, review_id: str, **fields) -> None:
        """
        Update arbitrary fields on an existing ReviewLine.
        Raises if ``review_id`` does not exist.
        """

    @abstractmethod
    def delete_review_lines(self, bill_id: str) -> None:
        """
        Delete all ReviewLines associated with ``bill_id``.
        Used when a bill is re-scanned (old lines replaced by new ones).
        """

    # ------------------------------------------------------------------
    # Suppliers
    # ------------------------------------------------------------------

    @abstractmethod
    def get_supplier(self, supplier_id: str, shop_id: Optional[str] = None) -> Optional[Supplier]:
        """Return the Supplier with the given ``supplier_id`` (and optional ``shop_id``), or ``None``."""

    @abstractmethod
    def list_suppliers(
        self,
        active_only: bool = True,
        shop_id: Optional[str] = None,
    ) -> list[Supplier]:
        """
        Return suppliers for the shop.
        When ``active_only`` is True (the default), only suppliers whose
        ``active`` field is ``SupplierActive.YES`` are returned.
        """

    @abstractmethod
    def upsert_supplier(self, supplier: Supplier) -> None:
        """
        Insert or replace a Supplier record.
        If a supplier with the same ``supplier_id`` already exists, all
        fields are overwritten with the supplied values.
        """

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------

    @abstractmethod
    def get_product(self, sku: str, shop_id: Optional[str] = None) -> Optional[Product]:
        """Return the Product with the given ``sku`` (and optional ``shop_id``), or ``None``."""

    @abstractmethod
    def list_products(
        self,
        active_only: bool = True,
        shop_id: Optional[str] = None,
    ) -> list[Product]:
        """
        Return products for the shop.
        When ``active_only`` is True (the default), only products whose
        ``active`` field is ``ProductActive.YES`` are returned.
        """

    @abstractmethod
    def upsert_product(self, product: Product) -> None:
        """
        Insert or replace a Product record.
        If a product with the same ``sku`` already exists, all fields are
        overwritten with the supplied values.
        """

    # ------------------------------------------------------------------
    # Purchases
    # ------------------------------------------------------------------

    @abstractmethod
    def insert_purchase(self, purchase: Purchase) -> None:
        """Persist a new Purchase record.  Raises if ``purchase_id`` already exists."""

    @abstractmethod
    def get_purchases_by_bill(self, bill_id: str) -> list[Purchase]:
        """Return all Purchase records for the given ``bill_id``."""

    def list_purchases(
        self,
        limit: int = 50,
        shop_id: Optional[str] = None,
    ) -> list[Purchase]:
        """Return recently posted purchases for a shop (up to limit)."""
        return []

    def get_purchases_for_sku(
        self,
        sku: str,
        shop_id: Optional[str] = None,
    ) -> list[Purchase]:
        """Return all posted purchases for the given SKU ordered by invoice_date ascending."""
        return []

    @abstractmethod
    def get_purchases_for_sku_since(
        self,
        sku: str,
        since_dt: datetime,
        exclude_supplier: str,
        shop_id: Optional[str] = None,
    ) -> list[Purchase]:
        """
        Return all posted EX_GST Purchases for ``sku`` whose ``posted_at``
        is >= ``since_dt``, excluding purchases from ``exclude_supplier``,
        scoped to ``shop_id``.
        """

    @abstractmethod
    def has_duplicate_invoice(
        self,
        supplier_id: str,
        fy_start: date,
        fy_end: date,
        invoice_no: str,
        shop_id: Optional[str] = None,
    ) -> bool:
        """
        Return True if a POSTED bill already exists for the combination of
        ``supplier_id`` + ``invoice_no`` within [``fy_start``, ``fy_end``] (inclusive)
        scoped to ``shop_id``.
        """

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    @abstractmethod
    def insert_alert(self, alert: Alert) -> None:
        """Persist a new Alert record.  Raises if ``alert_id`` already exists."""

    @abstractmethod
    def get_oldest_pending_alert(self, shop_id: Optional[str] = None) -> Optional[Alert]:
        """
        Return the oldest Alert (by ``created_at``) whose status is PENDING
        and whose parent bill has status POSTED, or ``None`` if none exist.
        """

    def list_alerts(
        self,
        limit: int = 50,
        shop_id: Optional[str] = None,
    ) -> list[Alert]:
        """Return all alerts for a shop ordered by creation date descending (up to limit)."""
        return []

    def get_alert(self, alert_id: str, shop_id: Optional[str] = None) -> Optional[Alert]:
        """Return Alert by its alert_id (and optional shop_id), or None if not found."""
        return None

    @abstractmethod
    def update_alert(self, alert_id: str, **fields) -> None:
        """
        Update arbitrary fields on an existing Alert.
        Raises if ``alert_id`` does not exist.
        """

    # ------------------------------------------------------------------
    # Users & Authentication
    # ------------------------------------------------------------------

    def insert_user(self, user: User) -> None:
        """Persist a new User record."""
        pass

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Return User by exact user_id, or None if not found."""
        return None

    def get_user_by_username(self, username: str, shop_id: Optional[str] = None) -> Optional[User]:
        """Return User by username, or None if not found."""
        return None

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Return User by email, or None if not found."""
        return None

    def get_user_by_identifier(self, identifier: str) -> Optional[User]:
        """Return User matching either username or email, or None if not found."""
        return None

    def update_user_password(self, user_id: str, password_hash: str) -> None:
        """Update password hash for a user."""
        pass

    def update_user_email(self, user_id: str, email: str) -> None:
        """Update email address for a user."""
        pass

    def update_user_role(self, user_id: str, role: str) -> None:
        """Update role for a user."""
        pass

    def delete_user(self, user_id: str) -> None:
        """Remove a user by user_id."""
        pass

    def count_users(self, shop_id: Optional[str] = None) -> int:
        """Return total number of registered users (optionally scoped to shop)."""
        return 0

    def list_users(self, shop_id: Optional[str] = None) -> list[User]:
        """Return registered users (optionally scoped to shop)."""
        return []

    # ------------------------------------------------------------------
    # Setup Tokens (First-Time Admin Onboarding)
    # ------------------------------------------------------------------

    def create_setup_token(self, token_hash: str, expires_at: datetime) -> str:
        """Persist a one-time hashed setup token. Returns token_id."""
        return ""

    def verify_and_consume_setup_token(self, token_hash: str) -> bool:
        """Verify that token_hash is valid, unexpired, and unused, then consume it."""
        return False

    def has_active_setup_token(self) -> bool:
        """Return True if an unexpired and unused setup token exists."""
        return False

    def invalidate_all_setup_tokens(self) -> None:
        """Invalidate all setup tokens upon successful administrator provisioning."""
        pass

