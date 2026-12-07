"""Khata payable aging intelligence (7/15/30-day) and deduplicated due-date reminders."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Invoice,
    InvoiceStatus,
    NotificationLog,
    NotificationPreference,
    NotificationStatus,
    Supplier,
    User,
)
from app.providers.notifications import NotificationProvider
from app.providers.notifications.base import NotificationError, NotificationMessage


def build_khata_aging(
    db: Session,
    *,
    store_id: Optional[int],
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    today = as_of or datetime.now(timezone.utc).date()
    stmt = (
        select(Invoice, Supplier.name)
        .outerjoin(Supplier, Invoice.supplier_id == Supplier.id)
        .where(
            Invoice.status == InvoiceStatus.POSTED,
            Invoice.payment_status.in_(["UNPAID", "PARTIAL"]),
        )
    )
    if store_id is not None:
        stmt = stmt.where(Invoice.store_id == store_id)

    rows = db.execute(stmt).all()

    buckets = {
        "current_0_7d_paise": 0,
        "days_8_15_paise": 0,
        "days_16_30_paise": 0,
        "over_30d_paise": 0,
    }
    overdue_paise = 0
    upcoming_7d_paise = 0
    total_outstanding_paise = 0
    overdue_invoices: List[Dict[str, Any]] = []
    upcoming_invoices: List[Dict[str, Any]] = []
    by_supplier: Dict[str, int] = defaultdict(int)

    for inv, sup_name in rows:
        total = int(inv.total_paise or 0)
        paid = int(inv.paid_paise or 0)
        due_amt = max(0, total - paid)
        if due_amt <= 0:
            continue

        total_outstanding_paise += due_amt
        sup_label = sup_name or inv.extracted_supplier_name or "Unknown Supplier"
        by_supplier[sup_label] += due_amt

        ref_date = inv.invoice_date or inv.created_at.date()
        age_days = max(0, (today - ref_date).days)
        if age_days <= 7:
            buckets["current_0_7d_paise"] += due_amt
        elif age_days <= 15:
            buckets["days_8_15_paise"] += due_amt
        elif age_days <= 30:
            buckets["days_16_30_paise"] += due_amt
        else:
            buckets["over_30d_paise"] += due_amt

        if inv.due_date is not None:
            days_until_due = (inv.due_date - today).days
            item = {
                "invoice_id": inv.id,
                "invoice_uid": inv.invoice_uid,
                "invoice_number": inv.invoice_number,
                "supplier_name": sup_label,
                "due_date": inv.due_date.isoformat(),
                "due_paise": due_amt,
                "days_delta": days_until_due,
            }
            if days_until_due < 0:
                overdue_paise += due_amt
                overdue_invoices.append(item)
            elif days_until_due <= 7:
                upcoming_7d_paise += due_amt
                upcoming_invoices.append(item)

    overdue_invoices.sort(key=lambda x: x["days_delta"])
    upcoming_invoices.sort(key=lambda x: x["days_delta"])
    supplier_dues = [
        {"supplier_name": name, "outstanding_paise": amt}
        for name, amt in sorted(by_supplier.items(), key=lambda kv: kv[1], reverse=True)
    ]

    return {
        "as_of": today.isoformat(),
        "total_outstanding_paise": total_outstanding_paise,
        "overdue_paise": overdue_paise,
        "upcoming_7d_paise": upcoming_7d_paise,
        "aging_buckets": buckets,
        "overdue_invoices": overdue_invoices[:20],
        "upcoming_invoices": upcoming_invoices[:20],
        "supplier_dues": supplier_dues[:15],
    }


def dispatch_khata_reminders(
    db: Session,
    *,
    store_id: Optional[int],
    provider: NotificationProvider,
    upcoming_days: int = 3,
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    """Send deduplicated Khata due-date reminders respecting store notification preferences."""
    today = as_of or datetime.now(timezone.utc).date()
    today_start = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)

    owner_stmt = select(User).where(User.role.in_(["STORE_OWNER", "ADMIN", "OWNER"]), User.is_active.is_(True))
    if store_id is not None:
        owner_stmt = owner_stmt.where(User.store_id == store_id)
    owner = db.scalar(owner_stmt.order_by(User.id.asc()))

    if owner is None or not (owner.telegram_chat_id or "").strip():
        return {"sent_count": 0, "skipped_duplicates": 0, "reason": "no_connected_channel"}

    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == owner.id))
    if pref is not None and not pref.telegram_enabled:
        return {"sent_count": 0, "skipped_duplicates": 0, "reason": "notifications_disabled"}

    aging = build_khata_aging(db, store_id=store_id, as_of=today)
    candidates = [
        *aging["overdue_invoices"],
        *[u for u in aging["upcoming_invoices"] if u["days_delta"] <= upcoming_days],
    ]
    if not candidates:
        return {"sent_count": 0, "skipped_duplicates": 0, "reason": "no_dues_within_window"}

    # Deduplicate: at most 1 reminder per invoice_uid per day
    existing_today = {
        row.payload_preview or ""
        for row in db.scalars(
            select(NotificationLog).where(
                NotificationLog.store_id == store_id,
                NotificationLog.channel == "TELEGRAM_KHATA",
                NotificationLog.created_at >= today_start,
            )
        ).all()
    }

    sent_count = 0
    skipped = 0
    for item in candidates[:10]:
        tag = f"[{item['invoice_uid']}]"
        if any(tag in prev for prev in existing_today):
            skipped += 1
            continue
        amt_inr = f"₹{item['due_paise'] / 100:,.2f}"
        status_txt = (
            f"OVERDUE by {abs(item['days_delta'])}d"
            if item["days_delta"] < 0
            else f"Due in {item['days_delta']}d ({item['due_date']})"
        )
        msg = f"Khata Reminder {tag}\nSupplier: {item['supplier_name']}\nAmount Due: {amt_inr}\nStatus: {status_txt}"
        dedup_key = f"khata:{item['invoice_uid']}:{today.isoformat()}"
        try:
            provider.send_message(
                NotificationMessage(
                    recipient=owner.telegram_chat_id,
                    text=msg,
                    dedup_key=dedup_key,
                    parse_mode="HTML",
                )
            )
            ok = True
            err_msg = None
        except NotificationError as exc:
            ok = False
            err_msg = str(exc)
        db.add(
            NotificationLog(
                store_id=store_id,
                alert_id=None,
                event_type="KHATA_REMINDER",
                channel="TELEGRAM_KHATA",
                recipient=owner.telegram_chat_id,
                dedup_key=dedup_key,
                status=NotificationStatus.SENT if ok else NotificationStatus.FAILED,
                payload_preview=msg[:300],
                error_message=err_msg,
                sent_at=datetime.now(timezone.utc) if ok else None,
            )
        )
        if ok:
            sent_count += 1
    db.commit()
    return {"sent_count": sent_count, "skipped_duplicates": skipped, "reason": "ok"}
