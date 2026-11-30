"""
app/storage/sqlite_store.py
===========================
SQLite-backed implementation of ``BaseStore``.

Design decisions
----------------
* Uses Python's built-in ``sqlite3`` module — no third-party ORM.
* Thread safety: each call acquires a connection from a
  ``threading.local()`` cache so that the same thread always reuses the
  same connection (avoiding "objects created in a thread can only be
  used in that same thread" errors from SQLite's check_same_thread).
* All monetary amounts are stored as INTEGER paise.
* All datetime values are stored as ISO-8601 TEXT (UTC).
* All date values are stored as TEXT 'YYYY-MM-DD'.
* Enum fields are stored as their ``.value`` string.
* Parameterised queries only — no f-string SQL interpolation.
* ``PRAGMA journal_mode=WAL`` is set per-connection for better
  read/write concurrency.
* ``PRAGMA foreign_keys=ON`` is set per-connection for referential
  integrity enforcement.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from app.models import (
    Alert,
    AlertStatus,
    Bill,
    BillStatus,
    CostBasis,
    HeaderVerified,
    Product,
    ProductActive,
    Purchase,
    Reviewed,
    ReviewLine,
    Shop,
    StaffInvite,
    Supplier,
    SupplierActive,
    User,
    UserRole,
)
from app.storage.base import DEFAULT_SHOP_ID, BaseStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dt_to_str(dt: Optional[datetime]) -> Optional[str]:
    """Convert a datetime to an ISO-8601 string (UTC), or None."""
    if dt is None:
        return None
    return dt.isoformat()


def _str_to_dt(s: Optional[str]) -> Optional[datetime]:
    """Parse an ISO-8601 string to a datetime, or return None."""
    if s is None:
        return None
    # Handle both 'Z' suffix and '+00:00' offset
    s = s.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        # Fallback for plain ISO without timezone
        return datetime.fromisoformat(s.rstrip("+00:00").rstrip("Z"))


def _date_to_str(d: Optional[date]) -> Optional[str]:
    """Convert a date to 'YYYY-MM-DD' string, or None."""
    if d is None:
        return None
    return d.isoformat()


def _str_to_date(s: Optional[str]) -> Optional[date]:
    """Parse a 'YYYY-MM-DD' string to a date, or return None."""
    if s is None:
        return None
    return date.fromisoformat(s)


def _decimal_to_str(d: Optional[Decimal]) -> Optional[str]:
    """Serialise a Decimal as a plain string for TEXT storage."""
    if d is None:
        return None
    return str(d)


def _str_to_decimal(s: Optional[str]) -> Optional[Decimal]:
    """Deserialise a TEXT column back to Decimal."""
    if s is None:
        return None
    return Decimal(s)


# ---------------------------------------------------------------------------
# Row → dataclass converters
# ---------------------------------------------------------------------------

def _row_to_shop(row: sqlite3.Row) -> Shop:
    return Shop(
        shop_id=row["shop_id"],
        name=row["name"],
        owner_id=row["owner_id"],
        gstin=row["gstin"] if "gstin" in row.keys() else None,
        phone=row["phone"] if "phone" in row.keys() else None,
        address=row["address"] if "address" in row.keys() else None,
        created_at=_str_to_dt(row["created_at"]) or datetime.now(timezone.utc),
        updated_at=_str_to_dt(row["updated_at"]) if "updated_at" in row.keys() and row["updated_at"] else None,
    )


def _row_to_staff_invite(row: sqlite3.Row) -> StaffInvite:
    return StaffInvite(
        invite_id=row["invite_id"],
        shop_id=row["shop_id"],
        email=row["email"],
        role=row["role"],
        token=row["token"],
        invited_by=row["invited_by"],
        created_at=_str_to_dt(row["created_at"]) or datetime.now(timezone.utc),
        expires_at=_str_to_dt(row["expires_at"]) or (datetime.now(timezone.utc) + timedelta(days=7)),
        accepted_at=_str_to_dt(row["accepted_at"]) if "accepted_at" in row.keys() and row["accepted_at"] else None,
    )


def _row_to_bill(row: sqlite3.Row) -> Bill:
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    return Bill(
        bill_id=row["bill_id"],
        sender=row["sender"],
        media_id=row["media_id"],
        mime_type=row["mime_type"],
        received_at=_str_to_dt(row["received_at"]),  # type: ignore[arg-type]
        status=BillStatus(row["status"]),
        scan_id=row["scan_id"],
        scan_started_at=_str_to_dt(row["scan_started_at"]),
        supplier_raw=row["supplier_raw"],
        invoice_no=row["invoice_no"],
        invoice_date=row["invoice_date"],
        currency=row["currency"],
        invoice_total=row["invoice_total"],
        notes=row["notes"],
        line_count=row["line_count"],
        supplier_id=row["supplier_id"],
        cost_basis=CostBasis(row["cost_basis"]) if row["cost_basis"] else None,
        verified_net_total=_str_to_decimal(row["verified_net_total"]),
        header_verified=HeaderVerified(row["header_verified"]) if row["header_verified"] else None,
        reviewer=row["reviewer"],
        posted_at=_str_to_dt(row["posted_at"]),
        reason=row["reason"],
        shop_id=shop_id,
    )


def _row_to_review_line(row: sqlite3.Row) -> ReviewLine:
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    return ReviewLine(
        review_id=row["review_id"],
        bill_id=row["bill_id"],
        scan_id=row["scan_id"],
        line_no=row["line_no"],
        product_raw=row["product_raw"],
        pack_raw=row["pack_raw"],
        quantity_raw=row["quantity_raw"],
        unit_raw=row["unit_raw"],
        rate_raw=row["rate_raw"],
        line_total_raw=row["line_total_raw"],
        sku=row["sku"],
        received_units=row["received_units"],
        net_amount=_str_to_decimal(row["net_amount"]),
        reviewed=Reviewed(row["reviewed"]),
        shop_id=shop_id,
    )


def _row_to_supplier(row: sqlite3.Row) -> Supplier:
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    return Supplier(
        supplier_id=row["supplier_id"],
        supplier_name=row["supplier_name"],
        active=SupplierActive(row["active"]),
        shop_id=shop_id,
    )


def _row_to_product(row: sqlite3.Row) -> Product:
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    return Product(
        sku=row["sku"],
        product_name=row["product_name"],
        base_unit=row["base_unit"],
        active=ProductActive(row["active"]),
        shop_id=shop_id,
    )


def _row_to_purchase(row: sqlite3.Row) -> Purchase:
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    return Purchase(
        purchase_id=row["purchase_id"],
        bill_id=row["bill_id"],
        sku=row["sku"],
        supplier_id=row["supplier_id"],
        invoice_no=row["invoice_no"],
        invoice_date=_str_to_date(row["invoice_date"]),  # type: ignore[arg-type]
        cost_basis=CostBasis(row["cost_basis"]),
        units=row["units"],
        net_paise=row["net_paise"],
        posted_at=_str_to_dt(row["posted_at"]),  # type: ignore[arg-type]
        shop_id=shop_id,
    )


def _row_to_alert(row: sqlite3.Row) -> Alert:
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    return Alert(
        alert_id=row["alert_id"],
        bill_id=row["bill_id"],
        sku=row["sku"],
        low_supplier=row["low_supplier"],
        high_supplier=row["high_supplier"],
        low_date=_str_to_date(row["low_date"]),  # type: ignore[arg-type]
        high_date=_str_to_date(row["high_date"]),  # type: ignore[arg-type]
        low_bill=row["low_bill"],
        high_bill=row["high_bill"],
        low_rate=row["low_rate"],
        high_rate=row["high_rate"],
        gap_pct=row["gap_pct"],
        status=AlertStatus(row["status"]),
        created_at=_str_to_dt(row["created_at"]),  # type: ignore[arg-type]
        attempted_at=_str_to_dt(row["attempted_at"]),
        sent_at=_str_to_dt(row["sent_at"]),
        wamid=row["wamid"],
        shop_id=shop_id,
    )


def _row_to_user(row: sqlite3.Row) -> User:
    created = _str_to_dt(row["created_at"]) or datetime.now(timezone.utc)
    updated = _str_to_dt(row["updated_at"]) if "updated_at" in row.keys() and row["updated_at"] else None
    shop_id = row["shop_id"] if "shop_id" in row.keys() and row["shop_id"] else DEFAULT_SHOP_ID
    full_name = row["full_name"] if "full_name" in row.keys() else None
    role_raw = row["role"] if "role" in row.keys() else "OWNER"
    role_norm = UserRole.from_str(role_raw).value
    return User(
        user_id=row["user_id"],
        username=row["username"],
        email=row["email"],
        password_hash=row["password_hash"],
        role=role_norm,
        shop_id=shop_id,
        full_name=full_name,
        created_at=created,
        updated_at=updated,
    )


# ---------------------------------------------------------------------------
# SQLiteStore
# ---------------------------------------------------------------------------

class SQLiteStore(BaseStore):
    """
    SQLite-backed implementation of ``BaseStore``.

    Parameters
    ----------
    db_path:
        File-system path to the SQLite database file, or ``":memory:"`` for
        an in-process in-memory database (useful for unit tests).
    """

    # Allowed field names per table, used by update_* methods to validate
    # caller-supplied keyword arguments and build safe UPDATE statements.
    _BILL_FIELDS: frozenset[str] = frozenset({
        "sender", "media_id", "mime_type", "received_at", "status",
        "scan_id", "scan_started_at", "supplier_raw", "invoice_no",
        "invoice_date", "currency", "invoice_total", "notes", "line_count",
        "supplier_id", "cost_basis", "verified_net_total", "header_verified",
        "reviewer", "posted_at", "reason", "shop_id",
    })

    _REVIEW_LINE_FIELDS: frozenset[str] = frozenset({
        "bill_id", "scan_id", "line_no", "product_raw", "pack_raw",
        "quantity_raw", "unit_raw", "rate_raw", "line_total_raw",
        "sku", "received_units", "net_amount", "reviewed", "shop_id",
    })

    _ALERT_FIELDS: frozenset[str] = frozenset({
        "bill_id", "sku", "low_supplier", "high_supplier", "low_date",
        "high_date", "low_bill", "high_bill", "low_rate", "high_rate",
        "gap_pct", "status", "created_at", "attempted_at", "sent_at", "wamid", "shop_id",
    })

    _SHOP_FIELDS: frozenset[str] = frozenset({
        "name", "owner_id", "gstin", "phone", "address", "updated_at",
    })

    def __init__(self, db_path: str = ":memory:") -> None:
        self._db_path = db_path
        self._local = threading.local()
        self._shared_conn: Optional[sqlite3.Connection] = None
        if db_path == ":memory:":
            # In-memory SQLite: share a single connection across all threads so that
            # TestClient / worker threads access the identical database instance.
            self._shared_conn = sqlite3.connect(
                ":memory:",
                check_same_thread=False,
                detect_types=sqlite3.PARSE_DECLTYPES,
            )
            self._shared_conn.row_factory = sqlite3.Row
            self._shared_conn.execute("PRAGMA foreign_keys=ON")
        else:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def _get_conn(self) -> sqlite3.Connection:
        """
        Return a per-thread SQLite connection, or the shared connection for in-memory databases.
        """
        if self._shared_conn is not None:
            return self._shared_conn

        conn: Optional[sqlite3.Connection] = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(
                self._db_path,
                timeout=30.0,
                check_same_thread=False,
                detect_types=sqlite3.PARSE_DECLTYPES,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=30000")
            self._local.conn = conn
        return conn

    def backup(self, dest_path: str) -> None:
        """
        Perform an online, crash-consistent hot backup of the SQLite database
        using the native SQLite online backup API.
        """
        dest_conn = sqlite3.connect(dest_path)
        try:
            with dest_conn:
                src_conn = self._get_conn()
                src_conn.backup(dest_conn, pages=100)
        finally:
            dest_conn.close()

    def close(self) -> None:
        """Close any open SQLite connections."""
        if self._shared_conn is not None:
            try:
                self._shared_conn.close()
            except Exception:
                pass
            self._shared_conn = None
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._local.conn = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def create_tables(self) -> None:
        """Create all multi-tenant tables and apply safe data migrations."""
        conn = self._get_conn()
        with conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS shops (
                    shop_id    TEXT PRIMARY KEY,
                    name       TEXT NOT NULL,
                    owner_id   TEXT NOT NULL,
                    gstin      TEXT,
                    phone      TEXT,
                    address    TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS staff_invites (
                    invite_id   TEXT PRIMARY KEY,
                    shop_id     TEXT NOT NULL,
                    email       TEXT NOT NULL,
                    role        TEXT NOT NULL,
                    token       TEXT UNIQUE NOT NULL,
                    invited_by  TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    expires_at  TEXT NOT NULL,
                    accepted_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_staff_invites_shop
                    ON staff_invites (shop_id);
                CREATE INDEX IF NOT EXISTS idx_staff_invites_token
                    ON staff_invites (token);

                CREATE TABLE IF NOT EXISTS suppliers (
                    supplier_id   TEXT NOT NULL,
                    shop_id       TEXT NOT NULL DEFAULT 'shop_default',
                    supplier_name TEXT NOT NULL,
                    active        TEXT NOT NULL DEFAULT 'YES'
                );

                CREATE TABLE IF NOT EXISTS products (
                    sku           TEXT NOT NULL,
                    shop_id       TEXT NOT NULL DEFAULT 'shop_default',
                    product_name  TEXT NOT NULL,
                    base_unit     TEXT NOT NULL DEFAULT 'PACK',
                    active        TEXT NOT NULL DEFAULT 'YES'
                );

                CREATE TABLE IF NOT EXISTS bills (
                    bill_id              TEXT PRIMARY KEY,
                    sender               TEXT NOT NULL,
                    media_id             TEXT NOT NULL,
                    mime_type            TEXT NOT NULL,
                    received_at          TEXT NOT NULL,
                    status               TEXT NOT NULL DEFAULT 'QUEUED',
                    scan_id              TEXT,
                    scan_started_at      TEXT,
                    supplier_raw         TEXT,
                    invoice_no           TEXT,
                    invoice_date         TEXT,
                    currency             TEXT,
                    invoice_total        TEXT,
                    notes                TEXT,
                    line_count           INTEGER,
                    supplier_id          TEXT,
                    cost_basis           TEXT,
                    verified_net_total   TEXT,
                    header_verified      TEXT,
                    reviewer             TEXT,
                    posted_at            TEXT,
                    reason               TEXT,
                    shop_id              TEXT NOT NULL DEFAULT 'shop_default'
                );

                CREATE INDEX IF NOT EXISTS idx_bills_status_received
                    ON bills (status, received_at);

                CREATE TABLE IF NOT EXISTS review_lines (
                    review_id       TEXT PRIMARY KEY,
                    bill_id         TEXT NOT NULL,
                    scan_id         TEXT NOT NULL,
                    line_no         INTEGER NOT NULL,
                    product_raw     TEXT NOT NULL,
                    pack_raw        TEXT NOT NULL,
                    quantity_raw    TEXT NOT NULL,
                    unit_raw        TEXT NOT NULL,
                    rate_raw        TEXT NOT NULL,
                    line_total_raw  TEXT NOT NULL,
                    sku             TEXT,
                    received_units  INTEGER,
                    net_amount      TEXT,
                    reviewed        TEXT NOT NULL DEFAULT 'NO',
                    shop_id         TEXT NOT NULL DEFAULT 'shop_default'
                );

                CREATE INDEX IF NOT EXISTS idx_review_lines_bill_id
                    ON review_lines (bill_id, line_no);

                CREATE TABLE IF NOT EXISTS purchases (
                    purchase_id  TEXT PRIMARY KEY,
                    bill_id      TEXT NOT NULL,
                    sku          TEXT NOT NULL,
                    supplier_id  TEXT NOT NULL,
                    invoice_no   TEXT NOT NULL,
                    invoice_date TEXT NOT NULL,
                    cost_basis   TEXT NOT NULL,
                    units        INTEGER NOT NULL,
                    net_paise    INTEGER NOT NULL,
                    posted_at    TEXT NOT NULL,
                    shop_id      TEXT NOT NULL DEFAULT 'shop_default'
                );

                CREATE INDEX IF NOT EXISTS idx_purchases_sku_posted
                    ON purchases (sku, posted_at);
                CREATE INDEX IF NOT EXISTS idx_purchases_supplier_invoice
                    ON purchases (supplier_id, invoice_no, invoice_date);

                CREATE TABLE IF NOT EXISTS alerts (
                    alert_id      TEXT PRIMARY KEY,
                    bill_id       TEXT NOT NULL,
                    sku           TEXT NOT NULL,
                    low_supplier  TEXT NOT NULL,
                    high_supplier TEXT NOT NULL,
                    low_date      TEXT NOT NULL,
                    high_date     TEXT NOT NULL,
                    low_bill      TEXT NOT NULL,
                    high_bill     TEXT NOT NULL,
                    low_rate      INTEGER NOT NULL,
                    high_rate     INTEGER NOT NULL,
                    gap_pct       REAL NOT NULL,
                    status        TEXT NOT NULL DEFAULT 'PENDING',
                    created_at    TEXT NOT NULL,
                    attempted_at  TEXT,
                    sent_at       TEXT,
                    wamid         TEXT,
                    shop_id       TEXT NOT NULL DEFAULT 'shop_default'
                );

                CREATE INDEX IF NOT EXISTS idx_alerts_status_created
                    ON alerts (status, created_at);

                CREATE TABLE IF NOT EXISTS users (
                    user_id       TEXT PRIMARY KEY,
                    username      TEXT UNIQUE NOT NULL,
                    email         TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role          TEXT NOT NULL DEFAULT 'OWNER',
                    shop_id       TEXT NOT NULL DEFAULT 'shop_default',
                    full_name     TEXT,
                    created_at    TEXT NOT NULL,
                    updated_at    TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_users_username
                    ON users (username);
                CREATE INDEX IF NOT EXISTS idx_users_email
                    ON users (email);

                CREATE TABLE IF NOT EXISTS setup_tokens (
                    token_id   TEXT PRIMARY KEY,
                    token_hash TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    used_at    TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_setup_tokens_hash
                    ON setup_tokens (token_hash);
            """)

            # Safe migrations for existing deployments
            for tbl in ("bills", "review_lines", "purchases", "alerts", "users", "suppliers", "products"):
                try:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN shop_id TEXT DEFAULT '{DEFAULT_SHOP_ID}'")
                except sqlite3.OperationalError:
                    pass

            for col in ("full_name", "updated_at"):
                try:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
                except sqlite3.OperationalError:
                    pass

            # Multi-tenant indexes (safe after ensuring shop_id column exists)
            for idx_stmt in (
                "CREATE INDEX IF NOT EXISTS idx_bills_shop ON bills (shop_id, status, received_at)",
                "CREATE INDEX IF NOT EXISTS idx_review_lines_shop ON review_lines (shop_id, bill_id)",
                "CREATE INDEX IF NOT EXISTS idx_purchases_shop ON purchases (shop_id, sku, posted_at)",
                "CREATE INDEX IF NOT EXISTS idx_alerts_shop ON alerts (shop_id, status, created_at)",
                "CREATE INDEX IF NOT EXISTS idx_users_shop ON users (shop_id)",
            ):
                try:
                    conn.execute(idx_stmt)
                except sqlite3.OperationalError:
                    pass

            # Safe migration: ensure default shop exists
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.execute("SELECT count(*) FROM shops WHERE shop_id = ?", (DEFAULT_SHOP_ID,))
            if cur.fetchone()[0] == 0:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO shops (shop_id, name, owner_id, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (DEFAULT_SHOP_ID, "KiranaIQ Primary Store", "usr_admin", now_iso),
                )

            # Normalize data across legacy rows
            conn.execute(f"UPDATE users SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")
            conn.execute("UPDATE users SET role = 'OWNER' WHERE lower(role) = 'admin'")
            conn.execute(f"UPDATE bills SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")
            conn.execute(f"UPDATE review_lines SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")
            conn.execute(f"UPDATE purchases SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")
            conn.execute(f"UPDATE alerts SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")
            conn.execute(f"UPDATE suppliers SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")
            conn.execute(f"UPDATE products SET shop_id = '{DEFAULT_SHOP_ID}' WHERE shop_id IS NULL OR shop_id = ''")

    def seed_demo_data(self, shop_id: str = DEFAULT_SHOP_ID) -> None:
        """
        Insert demo suppliers and products for a shop if they are not already present.
        """
        conn = self._get_conn()
        with conn:
            # Ensure shop exists
            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                INSERT OR IGNORE INTO shops (shop_id, name, owner_id, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (shop_id, "KiranaIQ Store", "usr_admin", now_iso),
            )

            # --- Suppliers ---
            demo_suppliers = [
                ("SUP001", "Ramesh Traders", SupplierActive.YES.value),
                ("SUP002", "Suresh Wholesale", SupplierActive.YES.value),
            ]
            for s_id, s_name, active in demo_suppliers:
                cur = conn.execute(
                    "SELECT count(*) FROM suppliers WHERE supplier_id = ? AND shop_id = ?",
                    (s_id, shop_id),
                )
                if cur.fetchone()[0] == 0:
                    conn.execute(
                        "INSERT OR IGNORE INTO suppliers (supplier_id, supplier_name, active, shop_id) VALUES (?, ?, ?, ?)",
                        (s_id, s_name, active, shop_id),
                    )

            # --- Products ---
            demo_products = [
                ("BISCUIT-PARLEG-10", "Parle-G Biscuit 10pk", "PACK", ProductActive.YES.value),
                ("CHIPS-LAYS-26", "Lays Chips 26g", "PACK", ProductActive.YES.value),
                ("SOAP-LUX-100", "Lux Soap 100g", "BAR", ProductActive.YES.value),
            ]
            for sku, p_name, unit, active in demo_products:
                cur = conn.execute(
                    "SELECT count(*) FROM products WHERE sku = ? AND shop_id = ?",
                    (sku, shop_id),
                )
                if cur.fetchone()[0] == 0:
                    conn.execute(
                        "INSERT OR IGNORE INTO products (sku, product_name, base_unit, active, shop_id) VALUES (?, ?, ?, ?, ?)",
                        (sku, p_name, unit, active, shop_id),
                    )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _serialise_value(key: str, value: Any) -> Any:
        """
        Convert a Python value to its SQLite-storable form.
        Enums → str, datetime → ISO str, date → 'YYYY-MM-DD', Decimal → str.
        """
        if value is None:
            return None
        # Enum subclasses of str already compare as str, but .value is safest
        if hasattr(value, "value") and isinstance(value, str.__class__.__mro__[0]):
            # str Enum
            return value
        if hasattr(value, "value"):
            return value.value
        if isinstance(value, datetime):
            return _dt_to_str(value)
        if isinstance(value, date):
            return _date_to_str(value)
        if isinstance(value, Decimal):
            return _decimal_to_str(value)
        return value

    @classmethod
    def _build_update_sql(
        cls,
        table: str,
        pk_col: str,
        allowed: frozenset[str],
        fields: dict[str, Any],
    ) -> tuple[str, list[Any]]:
        """
        Build a parameterised UPDATE statement for ``table``.

        Only keys present in ``allowed`` are accepted; unknown keys raise
        ``ValueError`` to surface programmer errors early.

        Returns ``(sql, params)`` ready to pass to ``cursor.execute``.
        """
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(
                f"Unknown field(s) for {table}: {unknown!r}. "
                f"Allowed: {allowed!r}"
            )
        if not fields:
            raise ValueError("update_* called with no fields to update.")

        set_clauses = ", ".join(f"{k} = ?" for k in fields)
        params: list[Any] = [cls._serialise_value(k, v) for k, v in fields.items()]
        sql = f"UPDATE {table} SET {set_clauses} WHERE {pk_col} = ?"  # noqa: S608
        return sql, params

    # ------------------------------------------------------------------
    # Shops & Workspaces
    # ------------------------------------------------------------------

    def create_shop(self, shop: Shop) -> None:
        conn = self._get_conn()
        now_str = _dt_to_str(shop.created_at) or datetime.now(timezone.utc).isoformat()
        with conn:
            conn.execute(
                """
                INSERT INTO shops (shop_id, name, owner_id, gstin, phone, address, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    shop.shop_id,
                    shop.name.strip(),
                    shop.owner_id,
                    shop.gstin.strip() if shop.gstin else None,
                    shop.phone.strip() if shop.phone else None,
                    shop.address.strip() if shop.address else None,
                    now_str,
                    _dt_to_str(shop.updated_at),
                ),
            )

    def get_shop(self, shop_id: str) -> Optional[Shop]:
        if not shop_id:
            return None
        conn = self._get_conn()
        cur = conn.execute("SELECT * FROM shops WHERE shop_id = ?", (shop_id.strip(),))
        row = cur.fetchone()
        return _row_to_shop(row) if row else None

    def update_shop(self, shop_id: str, **fields) -> None:
        if not shop_id:
            raise KeyError("shop_id is required")
        if "updated_at" not in fields:
            fields["updated_at"] = datetime.now(timezone.utc)
        sql, params = self._build_update_sql("shops", "shop_id", self._SHOP_FIELDS, fields)
        params.append(shop_id.strip())
        conn = self._get_conn()
        with conn:
            cur = conn.execute(sql, params)
        if cur.rowcount == 0:
            raise KeyError(f"Shop not found: {shop_id!r}")

    def list_shops(self) -> list[Shop]:
        conn = self._get_conn()
        cur = conn.execute("SELECT * FROM shops ORDER BY created_at ASC")
        return [_row_to_shop(row) for row in cur.fetchall()]

    def count_shops(self) -> int:
        conn = self._get_conn()
        cur = conn.execute("SELECT count(*) FROM shops")
        return int(cur.fetchone()[0])

    # ------------------------------------------------------------------
    # Staff Invitations
    # ------------------------------------------------------------------

    def create_staff_invite(self, invite: StaffInvite) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                """
                INSERT INTO staff_invites (
                    invite_id, shop_id, email, role, token, invited_by, created_at, expires_at, accepted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invite.invite_id,
                    invite.shop_id,
                    invite.email.strip().lower(),
                    invite.role,
                    invite.token,
                    invite.invited_by,
                    _dt_to_str(invite.created_at),
                    _dt_to_str(invite.expires_at),
                    _dt_to_str(invite.accepted_at),
                ),
            )

    def get_staff_invite(self, token: str) -> Optional[StaffInvite]:
        if not token:
            return None
        conn = self._get_conn()
        cur = conn.execute("SELECT * FROM staff_invites WHERE token = ?", (token.strip(),))
        row = cur.fetchone()
        return _row_to_staff_invite(row) if row else None

    def list_staff_invites(self, shop_id: str) -> list[StaffInvite]:
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT * FROM staff_invites WHERE shop_id = ? AND accepted_at IS NULL ORDER BY created_at DESC",
            (shop_id,),
        )
        return [_row_to_staff_invite(row) for row in cur.fetchall()]

    def revoke_staff_invite(self, invite_id: str, shop_id: str) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                "DELETE FROM staff_invites WHERE invite_id = ? AND shop_id = ?",
                (invite_id, shop_id),
            )

    def consume_staff_invite(self, token: str) -> Optional[StaffInvite]:
        if not token:
            return None
        conn = self._get_conn()
        now_dt = datetime.now(timezone.utc)
        now_str = now_dt.isoformat()
        with conn:
            cur = conn.execute("SELECT * FROM staff_invites WHERE token = ?", (token.strip(),))
            row = cur.fetchone()
            if not row or row["accepted_at"] is not None:
                return None
            try:
                exp_dt = datetime.fromisoformat(row["expires_at"])
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt <= now_dt:
                    return None
            except Exception:
                return None
            upd = conn.execute(
                "UPDATE staff_invites SET accepted_at = ? WHERE token = ? AND accepted_at IS NULL",
                (now_str, token.strip()),
            )
            if upd.rowcount > 0:
                cur2 = conn.execute("SELECT * FROM staff_invites WHERE token = ?", (token.strip(),))
                return _row_to_staff_invite(cur2.fetchone())
        return None

    # ------------------------------------------------------------------
    # Bills
    # ------------------------------------------------------------------

    def insert_bill(self, bill: Bill) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                """
                INSERT INTO bills (
                    bill_id, sender, media_id, mime_type, received_at,
                    status, scan_id, scan_started_at, supplier_raw,
                    invoice_no, invoice_date, currency, invoice_total,
                    notes, line_count, supplier_id, cost_basis,
                    verified_net_total, header_verified, reviewer,
                    posted_at, reason, shop_id
                ) VALUES (
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?
                )
                """,
                (
                    bill.bill_id,
                    bill.sender,
                    bill.media_id,
                    bill.mime_type,
                    _dt_to_str(bill.received_at),
                    bill.status.value,
                    bill.scan_id,
                    _dt_to_str(bill.scan_started_at),
                    bill.supplier_raw,
                    bill.invoice_no,
                    bill.invoice_date,
                    bill.currency,
                    bill.invoice_total,
                    bill.notes,
                    bill.line_count,
                    bill.supplier_id,
                    bill.cost_basis.value if bill.cost_basis else None,
                    _decimal_to_str(bill.verified_net_total),
                    bill.header_verified.value if bill.header_verified else None,
                    bill.reviewer,
                    _dt_to_str(bill.posted_at),
                    bill.reason,
                    bill.shop_id or DEFAULT_SHOP_ID,
                ),
            )

    def get_bill(self, bill_id: str, shop_id: Optional[str] = None) -> Optional[Bill]:
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM bills WHERE bill_id = ? AND shop_id = ?",
                (bill_id, shop_id),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM bills WHERE bill_id = ?", (bill_id,)
            )
        row = cur.fetchone()
        return _row_to_bill(row) if row else None

    def update_bill(self, bill_id: str, **fields) -> None:
        sql, params = self._build_update_sql(
            "bills", "bill_id", self._BILL_FIELDS, fields
        )
        params.append(bill_id)
        conn = self._get_conn()
        with conn:
            cur = conn.execute(sql, params)
        if cur.rowcount == 0:
            raise KeyError(f"Bill not found: {bill_id!r}")

    def list_bills(
        self,
        status: Optional[BillStatus] = None,
        shop_id: Optional[str] = None,
    ) -> list[Bill]:
        conn = self._get_conn()
        conditions = []
        params = []
        if shop_id:
            conditions.append("shop_id = ?")
            params.append(shop_id)
        if status is not None:
            conditions.append("status = ?")
            params.append(status.value)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        cur = conn.execute(
            f"SELECT * FROM bills {where_clause} ORDER BY received_at ASC",
            tuple(params),
        )
        return [_row_to_bill(row) for row in cur.fetchall()]

    def get_oldest_queued_bill(self, shop_id: Optional[str] = None) -> Optional[Bill]:
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT * FROM bills
                WHERE  status = ? AND shop_id = ?
                ORDER  BY received_at ASC
                LIMIT  1
                """,
                (BillStatus.QUEUED.value, shop_id),
            )
        else:
            cur = conn.execute(
                """
                SELECT * FROM bills
                WHERE  status = ?
                ORDER  BY received_at ASC
                LIMIT  1
                """,
                (BillStatus.QUEUED.value,),
            )
        row = cur.fetchone()
        return _row_to_bill(row) if row else None

    def get_oldest_approved_bill(self, shop_id: Optional[str] = None) -> Optional[Bill]:
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT * FROM bills
                WHERE  status = ? AND shop_id = ?
                ORDER  BY received_at ASC
                LIMIT  1
                """,
                (BillStatus.APPROVED.value, shop_id),
            )
        else:
            cur = conn.execute(
                """
                SELECT * FROM bills
                WHERE  status = ?
                ORDER  BY received_at ASC
                LIMIT  1
                """,
                (BillStatus.APPROVED.value,),
            )
        row = cur.fetchone()
        return _row_to_bill(row) if row else None

    # ------------------------------------------------------------------
    # ReviewLines
    # ------------------------------------------------------------------

    def insert_review_line(self, line: ReviewLine) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                """
                INSERT INTO review_lines (
                    review_id, bill_id, scan_id, line_no,
                    product_raw, pack_raw, quantity_raw, unit_raw,
                    rate_raw, line_total_raw,
                    sku, received_units, net_amount, reviewed, shop_id
                ) VALUES (
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?, ?
                )
                """,
                (
                    line.review_id,
                    line.bill_id,
                    line.scan_id,
                    line.line_no,
                    line.product_raw,
                    line.pack_raw,
                    line.quantity_raw,
                    line.unit_raw,
                    line.rate_raw,
                    line.line_total_raw,
                    line.sku,
                    line.received_units,
                    _decimal_to_str(line.net_amount),
                    line.reviewed.value,
                    line.shop_id or DEFAULT_SHOP_ID,
                ),
            )

    def get_review_lines(self, bill_id: str, shop_id: Optional[str] = None) -> list[ReviewLine]:
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT * FROM review_lines
                WHERE  bill_id = ? AND shop_id = ?
                ORDER  BY line_no ASC
                """,
                (bill_id, shop_id),
            )
        else:
            cur = conn.execute(
                """
                SELECT * FROM review_lines
                WHERE  bill_id = ?
                ORDER  BY line_no ASC
                """,
                (bill_id,),
            )
        return [_row_to_review_line(row) for row in cur.fetchall()]

    def update_review_line(self, review_id: str, **fields) -> None:
        sql, params = self._build_update_sql(
            "review_lines", "review_id", self._REVIEW_LINE_FIELDS, fields
        )
        params.append(review_id)
        conn = self._get_conn()
        with conn:
            cur = conn.execute(sql, params)
        if cur.rowcount == 0:
            raise KeyError(f"ReviewLine not found: {review_id!r}")

    def delete_review_lines(self, bill_id: str) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                "DELETE FROM review_lines WHERE bill_id = ?", (bill_id,)
            )

    # ------------------------------------------------------------------
    # Suppliers
    # ------------------------------------------------------------------

    def get_supplier(self, supplier_id: str, shop_id: Optional[str] = None) -> Optional[Supplier]:
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM suppliers WHERE supplier_id = ? AND shop_id = ?",
                (supplier_id, shop_id),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,)
            )
        row = cur.fetchone()
        return _row_to_supplier(row) if row else None

    def list_suppliers(
        self,
        active_only: bool = True,
        shop_id: Optional[str] = None,
    ) -> list[Supplier]:
        conn = self._get_conn()
        conditions = []
        params = []
        if shop_id:
            conditions.append("shop_id = ?")
            params.append(shop_id)
        if active_only:
            conditions.append("active = ?")
            params.append(SupplierActive.YES.value)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        cur = conn.execute(
            f"SELECT * FROM suppliers {where_clause} ORDER BY supplier_name ASC",
            tuple(params),
        )
        return [_row_to_supplier(row) for row in cur.fetchall()]

    def upsert_supplier(self, supplier: Supplier) -> None:
        conn = self._get_conn()
        target_shop = supplier.shop_id or DEFAULT_SHOP_ID
        with conn:
            cur = conn.execute(
                "SELECT count(*) FROM suppliers WHERE supplier_id = ? AND shop_id = ?",
                (supplier.supplier_id, target_shop),
            )
            if cur.fetchone()[0] > 0:
                conn.execute(
                    "UPDATE suppliers SET supplier_name = ?, active = ? WHERE supplier_id = ? AND shop_id = ?",
                    (supplier.supplier_name, supplier.active.value, supplier.supplier_id, target_shop),
                )
            else:
                conn.execute(
                    "INSERT INTO suppliers (supplier_id, supplier_name, active, shop_id) VALUES (?, ?, ?, ?)",
                    (supplier.supplier_id, supplier.supplier_name, supplier.active.value, target_shop),
                )

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------

    def get_product(self, sku: str, shop_id: Optional[str] = None) -> Optional[Product]:
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM products WHERE sku = ? AND shop_id = ?",
                (sku, shop_id),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM products WHERE sku = ?", (sku,)
            )
        row = cur.fetchone()
        return _row_to_product(row) if row else None

    def list_products(
        self,
        active_only: bool = True,
        shop_id: Optional[str] = None,
    ) -> list[Product]:
        conn = self._get_conn()
        conditions = []
        params = []
        if shop_id:
            conditions.append("shop_id = ?")
            params.append(shop_id)
        if active_only:
            conditions.append("active = ?")
            params.append(ProductActive.YES.value)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        cur = conn.execute(
            f"SELECT * FROM products {where_clause} ORDER BY product_name ASC",
            tuple(params),
        )
        return [_row_to_product(row) for row in cur.fetchall()]

    def upsert_product(self, product: Product) -> None:
        conn = self._get_conn()
        target_shop = product.shop_id or DEFAULT_SHOP_ID
        with conn:
            cur = conn.execute(
                "SELECT count(*) FROM products WHERE sku = ? AND shop_id = ?",
                (product.sku, target_shop),
            )
            if cur.fetchone()[0] > 0:
                conn.execute(
                    "UPDATE products SET product_name = ?, base_unit = ?, active = ? WHERE sku = ? AND shop_id = ?",
                    (product.product_name, product.base_unit, product.active.value, product.sku, target_shop),
                )
            else:
                conn.execute(
                    "INSERT INTO products (sku, product_name, base_unit, active, shop_id) VALUES (?, ?, ?, ?, ?)",
                    (product.sku, product.product_name, product.base_unit, product.active.value, target_shop),
                )

    # ------------------------------------------------------------------
    # Purchases
    # ------------------------------------------------------------------

    def insert_purchase(self, purchase: Purchase) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                """
                INSERT INTO purchases (
                    purchase_id, bill_id, sku, supplier_id,
                    invoice_no, invoice_date, cost_basis,
                    units, net_paise, posted_at, shop_id
                ) VALUES (
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?
                )
                """,
                (
                    purchase.purchase_id,
                    purchase.bill_id,
                    purchase.sku,
                    purchase.supplier_id,
                    purchase.invoice_no,
                    _date_to_str(purchase.invoice_date),
                    purchase.cost_basis.value,
                    purchase.units,
                    purchase.net_paise,
                    _dt_to_str(purchase.posted_at),
                    purchase.shop_id or DEFAULT_SHOP_ID,
                ),
            )

    def get_purchases_by_bill(self, bill_id: str) -> list[Purchase]:
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT * FROM purchases WHERE bill_id = ?", (bill_id,)
        )
        return [_row_to_purchase(row) for row in cur.fetchall()]

    def get_purchases_for_sku_since(
        self,
        sku: str,
        since_dt: datetime,
        exclude_supplier: str,
        shop_id: Optional[str] = None,
    ) -> list[Purchase]:
        """
        Return EX_GST purchases for ``sku`` posted at or after ``since_dt``
        from any supplier except ``exclude_supplier``, scoped to ``shop_id``.
        """
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT * FROM purchases
                WHERE  sku          = ?
                  AND  cost_basis   = ?
                  AND  posted_at   >= ?
                  AND  supplier_id != ?
                  AND  shop_id      = ?
                ORDER  BY posted_at DESC
                """,
                (
                    sku,
                    CostBasis.EX_GST.value,
                    _dt_to_str(since_dt),
                    exclude_supplier,
                    shop_id,
                ),
            )
        else:
            cur = conn.execute(
                """
                SELECT * FROM purchases
                WHERE  sku          = ?
                  AND  cost_basis   = ?
                  AND  posted_at   >= ?
                  AND  supplier_id != ?
                ORDER  BY posted_at DESC
                """,
                (
                    sku,
                    CostBasis.EX_GST.value,
                    _dt_to_str(since_dt),
                    exclude_supplier,
                ),
            )
        return [_row_to_purchase(row) for row in cur.fetchall()]

    def list_purchases(
        self,
        limit: int = 50,
        shop_id: Optional[str] = None,
    ) -> list[Purchase]:
        """Return recently posted purchases for a shop (up to limit)."""
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM purchases WHERE shop_id = ? ORDER BY posted_at DESC LIMIT ?",
                (shop_id, limit),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM purchases ORDER BY posted_at DESC LIMIT ?",
                (limit,),
            )
        return [_row_to_purchase(row) for row in cur.fetchall()]

    def get_purchases_for_sku(
        self,
        sku: str,
        shop_id: Optional[str] = None,
    ) -> list[Purchase]:
        """Return all posted purchases for the given SKU ordered by invoice_date ASC, posted_at ASC."""
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT * FROM purchases
                WHERE sku = ? AND shop_id = ?
                ORDER BY invoice_date ASC, posted_at ASC
                """,
                (sku, shop_id),
            )
        else:
            cur = conn.execute(
                """
                SELECT * FROM purchases
                WHERE sku = ?
                ORDER BY invoice_date ASC, posted_at ASC
                """,
                (sku,),
            )
        return [_row_to_purchase(row) for row in cur.fetchall()]

    def has_duplicate_invoice(
        self,
        supplier_id: str,
        fy_start: date,
        fy_end: date,
        invoice_no: str,
        shop_id: Optional[str] = None,
    ) -> bool:
        """
        Return True if a POSTED bill with the same supplier + invoice_no
        exists whose invoice_date falls within [fy_start, fy_end] (scoped to shop_id).
        """
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT 1
                FROM   purchases p
                JOIN   bills     b ON b.bill_id = p.bill_id
                WHERE  p.supplier_id  = ?
                  AND  p.invoice_no   = ?
                  AND  p.invoice_date >= ?
                  AND  p.invoice_date <= ?
                  AND  b.status       = ?
                  AND  b.shop_id      = ?
                LIMIT  1
                """,
                (
                    supplier_id,
                    invoice_no,
                    _date_to_str(fy_start),
                    _date_to_str(fy_end),
                    BillStatus.POSTED.value,
                    shop_id,
                ),
            )
        else:
            cur = conn.execute(
                """
                SELECT 1
                FROM   purchases p
                JOIN   bills     b ON b.bill_id = p.bill_id
                WHERE  p.supplier_id  = ?
                  AND  p.invoice_no   = ?
                  AND  p.invoice_date >= ?
                  AND  p.invoice_date <= ?
                  AND  b.status       = ?
                LIMIT  1
                """,
                (
                    supplier_id,
                    invoice_no,
                    _date_to_str(fy_start),
                    _date_to_str(fy_end),
                    BillStatus.POSTED.value,
                ),
            )
        return cur.fetchone() is not None

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    def insert_alert(self, alert: Alert) -> None:
        conn = self._get_conn()
        with conn:
            conn.execute(
                """
                INSERT INTO alerts (
                    alert_id, bill_id, sku,
                    low_supplier, high_supplier,
                    low_date, high_date,
                    low_bill, high_bill,
                    low_rate, high_rate, gap_pct,
                    status, created_at,
                    attempted_at, sent_at, wamid, shop_id
                ) VALUES (
                    ?, ?, ?,
                    ?, ?,
                    ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?
                )
                """,
                (
                    alert.alert_id,
                    alert.bill_id,
                    alert.sku,
                    alert.low_supplier,
                    alert.high_supplier,
                    _date_to_str(alert.low_date),
                    _date_to_str(alert.high_date),
                    alert.low_bill,
                    alert.high_bill,
                    alert.low_rate,
                    alert.high_rate,
                    alert.gap_pct,
                    alert.status.value,
                    _dt_to_str(alert.created_at),
                    _dt_to_str(alert.attempted_at),
                    _dt_to_str(alert.sent_at),
                    alert.wamid,
                    alert.shop_id or DEFAULT_SHOP_ID,
                ),
            )

    def get_oldest_pending_alert(self, shop_id: Optional[str] = None) -> Optional[Alert]:
        """
        Return the oldest PENDING alert whose parent bill is POSTED.
        """
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                """
                SELECT a.*
                FROM   alerts a
                JOIN   bills  b ON b.bill_id = a.bill_id
                WHERE  a.status = ?
                  AND  b.status = ?
                  AND  a.shop_id = ?
                ORDER  BY a.created_at ASC
                LIMIT  1
                """,
                (AlertStatus.PENDING.value, BillStatus.POSTED.value, shop_id),
            )
        else:
            cur = conn.execute(
                """
                SELECT a.*
                FROM   alerts a
                JOIN   bills  b ON b.bill_id = a.bill_id
                WHERE  a.status = ?
                  AND  b.status = ?
                ORDER  BY a.created_at ASC
                LIMIT  1
                """,
                (AlertStatus.PENDING.value, BillStatus.POSTED.value),
            )
        row = cur.fetchone()
        return _row_to_alert(row) if row else None

    def list_alerts(
        self,
        limit: int = 50,
        shop_id: Optional[str] = None,
    ) -> list[Alert]:
        """Return all alerts ordered by creation date descending (up to limit)."""
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM alerts WHERE shop_id = ? ORDER BY created_at DESC LIMIT ?",
                (shop_id, limit),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        return [_row_to_alert(row) for row in cur.fetchall()]

    def get_alert(self, alert_id: str, shop_id: Optional[str] = None) -> Optional[Alert]:
        """Return Alert by its alert_id, or None if not found."""
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM alerts WHERE alert_id = ? AND shop_id = ?",
                (alert_id, shop_id),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM alerts WHERE alert_id = ?",
                (alert_id,),
            )
        row = cur.fetchone()
        return _row_to_alert(row) if row else None

    def update_alert(self, alert_id: str, **fields) -> None:
        sql, params = self._build_update_sql(
            "alerts", "alert_id", self._ALERT_FIELDS, fields
        )
        params.append(alert_id)
        conn = self._get_conn()
        with conn:
            cur = conn.execute(sql, params)
        if cur.rowcount == 0:
            raise KeyError(f"Alert not found: {alert_id!r}")

    # ------------------------------------------------------------------
    # Users & Authentication
    # ------------------------------------------------------------------

    def insert_user(self, user: User) -> None:
        """Persist a new User record into the users table."""
        conn = self._get_conn()
        with conn:
            conn.execute(
                """
                INSERT INTO users (user_id, username, email, password_hash, role, shop_id, full_name, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user.user_id,
                    user.username.strip().lower(),
                    user.email.strip().lower(),
                    user.password_hash,
                    user.role,
                    user.shop_id or DEFAULT_SHOP_ID,
                    user.full_name,
                    _dt_to_str(user.created_at) or datetime.now(timezone.utc).isoformat(),
                ),
            )

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Return User by exact user_id, or None."""
        if not user_id:
            return None
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id.strip(),),
        )
        row = cur.fetchone()
        return _row_to_user(row) if row else None

    def get_user_by_username(self, username: str, shop_id: Optional[str] = None) -> Optional[User]:
        """Return User by exact (case-insensitive) username, or None."""
        if not username:
            return None
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute(
                "SELECT * FROM users WHERE lower(username) = lower(?) AND shop_id = ?",
                (username.strip(), shop_id),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM users WHERE lower(username) = lower(?)",
                (username.strip(),),
            )
        row = cur.fetchone()
        return _row_to_user(row) if row else None

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Return User by exact (case-insensitive) email, or None."""
        if not email:
            return None
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT * FROM users WHERE lower(email) = lower(?)",
            (email.strip(),),
        )
        row = cur.fetchone()
        return _row_to_user(row) if row else None

    def get_user_by_identifier(self, identifier: str) -> Optional[User]:
        """Return User matching either username or email (case-insensitive), or None."""
        if not identifier:
            return None
        clean_id = identifier.strip().lower()
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT * FROM users WHERE lower(username) = ? OR lower(email) = ?",
            (clean_id, clean_id),
        )
        row = cur.fetchone()
        return _row_to_user(row) if row else None

    def update_user_password(self, user_id: str, password_hash: str) -> None:
        """Update password hash and updated_at timestamp for a user."""
        if not user_id or not password_hash:
            raise ValueError("user_id and password_hash are required")
        conn = self._get_conn()
        now_str = datetime.now(timezone.utc).isoformat()
        with conn:
            cur = conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                (password_hash, now_str, user_id.strip()),
            )
            if cur.rowcount == 0:
                raise KeyError(f"User not found: {user_id!r}")

    def update_user_email(self, user_id: str, email: str) -> None:
        """Update email address and updated_at timestamp for a user."""
        if not user_id or not email:
            raise ValueError("user_id and email are required")
        conn = self._get_conn()
        now_str = datetime.now(timezone.utc).isoformat()
        with conn:
            cur = conn.execute(
                "UPDATE users SET email = ?, updated_at = ? WHERE user_id = ?",
                (email.strip().lower(), now_str, user_id.strip()),
            )
            if cur.rowcount == 0:
                raise KeyError(f"User not found: {user_id!r}")

    def update_user_role(self, user_id: str, role: str) -> None:
        """Update role and updated_at timestamp for a user."""
        if not user_id or not role:
            raise ValueError("user_id and role are required")
        conn = self._get_conn()
        now_str = datetime.now(timezone.utc).isoformat()
        with conn:
            cur = conn.execute(
                "UPDATE users SET role = ?, updated_at = ? WHERE user_id = ?",
                (role, now_str, user_id.strip()),
            )
            if cur.rowcount == 0:
                raise KeyError(f"User not found: {user_id!r}")

    def delete_user(self, user_id: str) -> None:
        """Delete a user by user_id."""
        if not user_id:
            return
        conn = self._get_conn()
        with conn:
            conn.execute("DELETE FROM users WHERE user_id = ?", (user_id.strip(),))

    def count_users(self, shop_id: Optional[str] = None) -> int:
        """Return total count of registered users (optionally scoped to shop)."""
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute("SELECT count(*) FROM users WHERE shop_id = ?", (shop_id,))
        else:
            cur = conn.execute("SELECT count(*) FROM users")
        return int(cur.fetchone()[0])

    def list_users(self, shop_id: Optional[str] = None) -> list[User]:
        """Return registered users (optionally scoped to shop) ordered by creation date ascending."""
        conn = self._get_conn()
        if shop_id:
            cur = conn.execute("SELECT * FROM users WHERE shop_id = ? ORDER BY created_at ASC", (shop_id,))
        else:
            cur = conn.execute("SELECT * FROM users ORDER BY created_at ASC")
        return [_row_to_user(row) for row in cur.fetchall()]

    # ------------------------------------------------------------------
    # Setup Tokens (First-Time Admin Onboarding)
    # ------------------------------------------------------------------

    def create_setup_token(self, token_hash: str, expires_at: datetime) -> str:
        """Persist a new one-time setup token hash. Returns token_id."""
        import secrets
        token_id = f"tok_{secrets.token_hex(8)}"
        now_str = datetime.now(timezone.utc).isoformat()
        exp_str = expires_at.astimezone(timezone.utc).isoformat()
        conn = self._get_conn()
        with conn:
            conn.execute(
                "INSERT INTO setup_tokens (token_id, token_hash, created_at, expires_at, used_at) "
                "VALUES (?, ?, ?, ?, NULL)",
                (token_id, token_hash, now_str, exp_str),
            )
        return token_id

    def verify_and_consume_setup_token(self, token_hash: str) -> bool:
        """
        Verify that token_hash exists, is unexpired, and has not been used.
        If valid, atomically marks it as used and returns True.
        """
        if not token_hash:
            return False
        conn = self._get_conn()
        now_dt = datetime.now(timezone.utc)
        now_str = now_dt.isoformat()
        with conn:
            cur = conn.execute(
                "SELECT token_id, expires_at, used_at FROM setup_tokens WHERE token_hash = ?",
                (token_hash,),
            )
            row = cur.fetchone()
            if not row:
                return False
            if row["used_at"] is not None:
                return False
            try:
                exp_dt = datetime.fromisoformat(row["expires_at"])
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            except Exception:
                return False
            if exp_dt <= now_dt:
                return False

            upd = conn.execute(
                "UPDATE setup_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL",
                (now_str, token_hash),
            )
            return upd.rowcount > 0

    def has_active_setup_token(self) -> bool:
        """Return True if an unexpired and unused setup token exists."""
        conn = self._get_conn()
        now_str = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            "SELECT count(*) FROM setup_tokens WHERE used_at IS NULL AND expires_at > ?",
            (now_str,),
        )
        return int(cur.fetchone()[0]) > 0

    def invalidate_all_setup_tokens(self) -> None:
        """Invalidate all pending setup tokens."""
        conn = self._get_conn()
        now_str = datetime.now(timezone.utc).isoformat()
        with conn:
            conn.execute(
                "UPDATE setup_tokens SET used_at = ? WHERE used_at IS NULL",
                (now_str,),
            )

