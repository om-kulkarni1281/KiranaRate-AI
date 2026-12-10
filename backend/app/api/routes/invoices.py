"""Invoice upload, listing, inspection, image streaming, review, and approval API routes."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_app_settings, get_db, require_csrf, require_current_user, require_owner_or_admin
from app.core.config import Settings
from app.core.security import enforce_rate_limit
from app.models import Invoice, InvoiceLine, InvoiceStatus, Product, Purchase, User
from app.schemas.invoices import (
    InvoiceDetailOut,
    InvoiceLineOut,
    InvoiceListResponse,
    InvoicePaymentUpdateRequest,
    InvoiceSummaryOut,
    ProposedSkuOut,
    RejectInvoiceRequest,
    ReviewUpdateRequest,
)
from app.services.audit_log import record_audit_event
from app.services.invoice_intake import (
    ingest_invoice_bytes,
    read_and_validate_upload,
    resolve_stored_image_path,
)
from app.services.notification_service import process_alerts_and_enqueue_after_posting
from app.services.scan_worker import scan_invoice_by_id
from app.services.storage import get_storage_backend
from app.services.sku_matcher import (
    build_sku_memory_lookup,
    propose_new_sku_for_line,
    suggest_product_match,
)
from app.services.unit_normalization import IncompatibleUnitError, normalize_purchase_for_product
from app.services.verification import (
    approve_and_post_invoice,
    reject_invoice,
    save_review_draft,
)

router = APIRouter(prefix="/invoices", tags=["invoices"])


def _to_summary(inv: Invoice) -> InvoiceSummaryOut:
    return InvoiceSummaryOut(
        id=inv.id,
        invoice_uid=inv.invoice_uid,
        source=inv.source,
        mime_type=inv.mime_type,
        file_size_bytes=inv.file_size_bytes,
        status=inv.status,
        supplier_id=inv.supplier_id,
        supplier_name=inv.supplier.name if inv.supplier else None,
        extracted_supplier_name=inv.extracted_supplier_name,
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date,
        currency=inv.currency,
        total_paise=inv.total_paise,
        payment_status=inv.payment_status,
        paid_paise=int(inv.paid_paise or 0),
        due_date=inv.due_date,
        paid_at=inv.paid_at,
        payment_note=inv.payment_note,
        line_count=len(inv.lines),
        retry_count=inv.retry_count,
        error_message=inv.error_message,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


def _to_detail(
    inv: Invoice,
    active_products: list[Product],
    db: Optional[Session] = None,
) -> InvoiceDetailOut:
    tax_breakdown = None
    if inv.tax_breakdown_json:
        try:
            tax_breakdown = json.loads(inv.tax_breakdown_json)
        except ValueError:
            tax_breakdown = None

    supplier_memory = None
    global_memory = None
    if db is not None:
        supplier_memory, global_memory = build_sku_memory_lookup(
            db,
            supplier_id=inv.supplier_id,
            active_product_ids={p.id for p in active_products},
        )

    sorted_lines = sorted(inv.lines, key=lambda l: l.line_number)
    matched_by_line_id: Dict[int, tuple[Optional[Product], Optional[int]]] = {}
    candidate_product_ids: set[int] = set()
    for ln in sorted_lines:
        if ln.is_verified and ln.product is not None:
            matched_by_line_id[ln.id] = (ln.product, 100)
            candidate_product_ids.add(ln.product.id)
        else:
            match = suggest_product_match(
                raw_name=ln.raw_product_name,
                raw_pack_size=ln.raw_pack_size,
                products=active_products,
                supplier_memory=supplier_memory,
                global_memory=global_memory,
            )
            matched_prod = ln.product or (match[0] if match is not None else None)
            confidence = match[1] if match is not None else (85 if ln.product is not None else None)
            matched_by_line_id[ln.id] = (matched_prod, confidence)
            if matched_prod is not None:
                candidate_product_ids.add(matched_prod.id)

    avg_by_product: Dict[int, int] = {}
    if db is not None and candidate_product_ids:
        cutoff_date = datetime.now(timezone.utc).date() - timedelta(days=90)
        avg_rows = db.execute(
            select(
                Purchase.product_id,
                func.avg(Purchase.normalized_unit_price_paise),
            )
            .where(
                Purchase.store_id == inv.store_id,
                Purchase.product_id.in_(candidate_product_ids),
                Purchase.is_comparable.is_(True),
                Purchase.purchase_date >= cutoff_date,
            )
            .group_by(Purchase.product_id)
        ).all()
        avg_by_product = {
            int(pid): int(round(float(avg_val)))
            for pid, avg_val in avg_rows
            if avg_val is not None
        }

    lines_out = []
    for ln in sorted_lines:
        matched_prod, confidence = matched_by_line_id[ln.id]
        hist_avg_paise: Optional[int] = None
        rate_hike_pct: Optional[float] = None
        rate_hike_flag = False

        if matched_prod is not None and matched_prod.id in avg_by_product:
            hist_avg_paise = avg_by_product[matched_prod.id]
            qty = ln.verified_quantity if ln.verified_quantity is not None else ln.raw_quantity
            unit = ln.verified_unit or ln.raw_unit
            line_total = (
                ln.verified_line_total_paise
                if ln.verified_line_total_paise is not None
                else ln.raw_line_total_paise
            )
            if (
                hist_avg_paise > 0
                and qty is not None
                and qty > 0
                and unit
                and line_total is not None
                and line_total >= 0
            ):
                try:
                    norm = normalize_purchase_for_product(
                        product=matched_prod,
                        verified_quantity=qty,
                        verified_unit=unit,
                        net_amount_paise=line_total,
                    )
                    if norm.is_comparable:
                        rate_hike_pct = round(
                            ((norm.normalized_unit_price_paise - hist_avg_paise) / hist_avg_paise) * 100.0,
                            1,
                        )
                        rate_hike_flag = rate_hike_pct >= 5.0
                except IncompatibleUnitError:
                    pass

        match_status = "NEEDS_CLARIFICATION"
        proposed_sku_out: Optional[ProposedSkuOut] = None
        if ln.product_id is not None and ln.product is not None:
            match_status = "EXISTING_MATCH"
        elif ln.product_id is None:
            suggestion = propose_new_sku_for_line(
                raw_name=ln.raw_product_name,
                raw_brand=ln.raw_brand,
                raw_pack_size=ln.raw_pack_size,
                raw_unit=ln.raw_unit,
                active_products=active_products,
            )
            if suggestion is not None:
                match_status = "NEW_SKU_SUGGESTED"
                proposed_sku_out = ProposedSkuOut(
                    name=suggestion.name,
                    brand=suggestion.brand,
                    sku_code=suggestion.sku_code,
                    pack_size_label=suggestion.pack_size_label,
                    pack_value=suggestion.pack_value,
                    pack_unit=suggestion.pack_unit,
                )

        lines_out.append(
            InvoiceLineOut(
                id=ln.id,
                line_number=ln.line_number,
                raw_product_name=ln.raw_product_name,
                raw_brand=ln.raw_brand,
                raw_pack_size=ln.raw_pack_size,
                raw_quantity=ln.raw_quantity,
                raw_unit=ln.raw_unit,
                raw_rate_paise=ln.raw_rate_paise,
                raw_discount_paise=ln.raw_discount_paise,
                raw_line_total_paise=ln.raw_line_total_paise,
                product_id=ln.product_id,
                product_sku=ln.product.sku_code if ln.product else None,
                product_name=ln.product.name if ln.product else None,
                product_canonical_unit_key=ln.product.canonical_unit_key if ln.product else None,
                suggested_match_confidence=confidence,
                verified_quantity=ln.verified_quantity,
                verified_unit=ln.verified_unit,
                verified_line_total_paise=ln.verified_line_total_paise,
                is_verified=ln.is_verified,
                historical_avg_rate_paise=hist_avg_paise,
                rate_hike_pct=rate_hike_pct,
                rate_hike_flag=rate_hike_flag,
                match_status=match_status,
                proposed_sku=proposed_sku_out,
            )
        )

    duplicate_uid: Optional[str] = None
    if (
        db is not None
        and inv.supplier_id is not None
        and inv.invoice_number
        and inv.invoice_date is not None
        and inv.status not in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED)
    ):
        dup_stmt = select(Invoice.invoice_uid).where(
            Invoice.id != inv.id,
            Invoice.status.in_([InvoiceStatus.POSTED, InvoiceStatus.APPROVED]),
            Invoice.supplier_id == inv.supplier_id,
            Invoice.invoice_number == inv.invoice_number,
            Invoice.invoice_date == inv.invoice_date,
        )
        if inv.store_id is not None:
            dup_stmt = dup_stmt.where(Invoice.store_id == inv.store_id)
        duplicate_uid = db.scalar(dup_stmt)

    return InvoiceDetailOut(
        id=inv.id,
        invoice_uid=inv.invoice_uid,
        source=inv.source,
        mime_type=inv.mime_type,
        file_size_bytes=inv.file_size_bytes,
        status=inv.status,
        supplier_id=inv.supplier_id,
        supplier_name=inv.supplier.name if inv.supplier else None,
        extracted_supplier_name=inv.extracted_supplier_name,
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date,
        currency=inv.currency,
        subtotal_paise=inv.subtotal_paise,
        tax_paise=inv.tax_paise,
        total_paise=inv.total_paise,
        payment_status=inv.payment_status,
        paid_paise=int(inv.paid_paise or 0),
        due_date=inv.due_date,
        paid_at=inv.paid_at,
        payment_note=inv.payment_note,
        tax_breakdown=tax_breakdown,
        line_count=len(inv.lines),
        retry_count=inv.retry_count,
        error_message=inv.error_message,
        reviewed_by=inv.reviewed_by,
        reviewed_at=inv.reviewed_at,
        rejection_reason=inv.rejection_reason,
        duplicate_posted_invoice_uid=duplicate_uid,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
        lines=lines_out,
    )


def _schedule_scan(request: Request, background_tasks: BackgroundTasks, invoice_id: int) -> None:
    background_tasks.add_task(
        scan_invoice_by_id,
        session_factory=request.app.state.session_factory,
        storage_dir=request.app.state.settings.storage_path,
        extractor=request.app.state.extractor,
        invoice_id=invoice_id,
    )


@router.get("", response_model=InvoiceListResponse)
def list_invoices(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    supplier_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> InvoiceListResponse:
    # Aggregate counts per status across this store's invoices
    count_q = select(Invoice.status, func.count())
    if _user.store_id is not None:
        count_q = count_q.where(Invoice.store_id == _user.store_id)
    raw_counts = db.execute(count_q.group_by(Invoice.status)).all()
    counts: Dict[str, int] = {st.value: 0 for st in InvoiceStatus}
    total_all = 0
    for st, cnt in raw_counts:
        counts[st.value] = int(cnt)
        total_all += int(cnt)
    counts["ALL"] = total_all

    stmt = (
        select(Invoice)
        .options(selectinload(Invoice.supplier), selectinload(Invoice.lines))
        .order_by(Invoice.created_at.desc(), Invoice.id.desc())
    )
    if _user.store_id is not None:
        stmt = stmt.where(Invoice.store_id == _user.store_id)

    if status_filter and status_filter.upper() != "ALL":
        if status_filter.upper() == "PROCESSING":
            stmt = stmt.where(Invoice.status.in_([InvoiceStatus.QUEUED, InvoiceStatus.SCANNING]))
        else:
            try:
                enum_st = InvoiceStatus(status_filter.upper())
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Invalid invoice status filter.",
                ) from exc
            stmt = stmt.where(Invoice.status == enum_st)

    if supplier_id is not None:
        stmt = stmt.where(Invoice.supplier_id == supplier_id)

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Invoice.invoice_uid.ilike(q),
                Invoice.invoice_number.ilike(q),
                Invoice.extracted_supplier_name.ilike(q),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total_matching = int(db.scalar(count_stmt) or 0)
    paged = list(db.scalars(stmt.limit(limit).offset(offset)).all())

    return InvoiceListResponse(
        items=[_to_summary(inv) for inv in paged],
        total=total_matching,
        status_counts=counts,
    )


@router.post(
    "/upload",
    response_model=InvoiceSummaryOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def upload_invoice(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> InvoiceSummaryOut:
    enforce_rate_limit(
        request,
        scope="invoice_upload",
        max_requests=cfg.rate_limit_api_per_minute,
        enabled=cfg.rate_limit_enabled,
    )

    raw_bytes, mime_type = await read_and_validate_upload(
        file, max_size_mb=cfg.max_upload_size_mb
    )
    invoice = ingest_invoice_bytes(
        db,
        storage_dir=cfg.storage_path,
        raw_bytes=raw_bytes,
        mime_type=mime_type,
        source="WEB",
        store_id=_user.store_id,
    )
    _schedule_scan(request, background_tasks, invoice.id)

    refreshed = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.supplier), selectinload(Invoice.lines))
        .where(Invoice.id == invoice.id)
    )
    return _to_summary(refreshed or invoice)


@router.get("/{invoice_id}", response_model=InvoiceDetailOut)
def get_invoice_detail(
    invoice_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> InvoiceDetailOut:
    inv_stmt = (
        select(Invoice)
        .options(
            selectinload(Invoice.supplier),
            selectinload(Invoice.lines).selectinload(InvoiceLine.product),
        )
        .where(Invoice.id == invoice_id)
    )
    if _user.store_id is not None:
        inv_stmt = inv_stmt.where(Invoice.store_id == _user.store_id)
    inv = db.scalar(inv_stmt)
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    prod_stmt = select(Product).where(Product.is_active.is_(True))
    if _user.store_id is not None:
        prod_stmt = prod_stmt.where(Product.store_id == _user.store_id)
    active_products = list(db.scalars(prod_stmt).all())
    return _to_detail(inv, active_products, db=db)


@router.get("/{invoice_id}/image")
def get_invoice_image(
    invoice_id: int,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    _user: User = Depends(require_current_user),
) -> Response:
    img_stmt = select(Invoice).where(Invoice.id == invoice_id)
    if _user.store_id is not None:
        img_stmt = img_stmt.where(Invoice.store_id == _user.store_id)
    inv = db.scalar(img_stmt)
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")

    security_headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Content-Security-Policy": (
            "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; "
            "img-src 'self' blob: data:; object-src 'self'; frame-ancestors 'self'"
        ),
        "Cache-Control": "private, max-age=300",
    }

    if cfg.storage_backend.strip().lower() == "s3":
        backend = get_storage_backend(cfg)
        try:
            payload = backend.get_bytes(inv.image_path)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stored invoice image file is missing.",
            ) from exc
        return Response(content=payload, media_type=inv.mime_type, headers=security_headers)

    image_path = resolve_stored_image_path(cfg.storage_path, inv.image_path)
    if not image_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored invoice image file is missing.",
        )

    return FileResponse(
        path=str(image_path),
        media_type=inv.mime_type,
        headers=security_headers,
    )


def _ensure_invoice_owned(db: Session, invoice_id: int, store_id: Optional[int]) -> None:
    stmt = select(Invoice.id).where(Invoice.id == invoice_id)
    if store_id is not None:
        stmt = stmt.where(Invoice.store_id == store_id)
    if db.scalar(stmt) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")


@router.post(
    "/{invoice_id}/rescan",
    response_model=InvoiceSummaryOut,
    dependencies=[Depends(require_csrf)],
)
def rescan_invoice(
    invoice_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> InvoiceSummaryOut:
    _ensure_invoice_owned(db, invoice_id, _user.store_id)
    inv = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.supplier), selectinload(Invoice.lines))
        .where(Invoice.id == invoice_id)
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    if inv.status not in (InvoiceStatus.SCAN_FAILED, InvoiceStatus.PENDING_REVIEW):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot rescan invoice in status {inv.status.value}.",
        )

    inv.status = InvoiceStatus.QUEUED
    inv.error_message = None
    db.commit()
    db.refresh(inv)
    _schedule_scan(request, background_tasks, inv.id)
    return _to_summary(inv)


@router.put(
    "/{invoice_id}/review",
    response_model=InvoiceDetailOut,
    dependencies=[Depends(require_csrf)],
)
def save_review(
    invoice_id: int,
    payload: ReviewUpdateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_current_user),
) -> InvoiceDetailOut:
    _ensure_invoice_owned(db, invoice_id, _user.store_id)
    updated = save_review_draft(db, invoice_id=invoice_id, payload=payload)
    prod_stmt = select(Product).where(Product.is_active.is_(True))
    if _user.store_id is not None:
        prod_stmt = prod_stmt.where(Product.store_id == _user.store_id)
    active_products = list(db.scalars(prod_stmt).all())
    return _to_detail(updated, active_products, db=db)


@router.post(
    "/{invoice_id}/approve",
    response_model=InvoiceDetailOut,
    dependencies=[Depends(require_csrf), Depends(require_owner_or_admin)],
)
def approve_invoice(
    invoice_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    payload: Optional[ReviewUpdateRequest] = None,
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
    user: User = Depends(require_current_user),
) -> InvoiceDetailOut:
    _ensure_invoice_owned(db, invoice_id, user.store_id)
    posted = approve_and_post_invoice(
        db,
        invoice_id=invoice_id,
        user_id=user.id,
        payload=payload,
    )
    purchase_ids = list(
        db.scalars(select(Purchase.id).where(Purchase.invoice_id == posted.id)).all()
    )
    if purchase_ids:
        background_tasks.add_task(
            process_alerts_and_enqueue_after_posting,
            session_factory=request.app.state.session_factory,
            provider=request.app.state.notification_provider,
            cfg=cfg,
            purchase_ids=purchase_ids,
        )
    prod_stmt = select(Product).where(Product.is_active.is_(True))
    if user.store_id is not None:
        prod_stmt = prod_stmt.where(Product.store_id == user.store_id)
    active_products = list(db.scalars(prod_stmt).all())
    record_audit_event(
        db,
        event_type="invoice_approved",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
        details={"invoice_id": posted.id, "invoice_uid": posted.invoice_uid},
        commit=True,
    )
    return _to_detail(posted, active_products)


@router.post(
    "/{invoice_id}/reject",
    response_model=InvoiceSummaryOut,
    dependencies=[Depends(require_csrf), Depends(require_owner_or_admin)],
)
def reject_invoice_route(
    invoice_id: int,
    payload: RejectInvoiceRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_current_user),
) -> InvoiceSummaryOut:
    _ensure_invoice_owned(db, invoice_id, user.store_id)
    rejected = reject_invoice(
        db,
        invoice_id=invoice_id,
        user_id=user.id,
        payload=payload,
    )
    record_audit_event(
        db,
        event_type="invoice_rejected",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
        details={"invoice_id": rejected.id, "invoice_uid": rejected.invoice_uid},
        commit=True,
    )
    refreshed = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.supplier), selectinload(Invoice.lines))
        .where(Invoice.id == rejected.id)
    )
    return _to_summary(refreshed or rejected)


@router.post(
    "/{invoice_id}/payment",
    response_model=InvoiceSummaryOut,
    dependencies=[Depends(require_csrf), Depends(require_owner_or_admin)],
)
def record_invoice_payment(
    invoice_id: int,
    payload: InvoicePaymentUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_current_user),
) -> InvoiceSummaryOut:
    """Record or update Khata payment status (UNPAID / PARTIAL / PAID) for a posted invoice."""
    _ensure_invoice_owned(db, invoice_id, user.store_id)
    inv = db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.supplier), selectinload(Invoice.lines))
        .where(Invoice.id == invoice_id)
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    if inv.status not in (InvoiceStatus.POSTED, InvoiceStatus.APPROVED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Payments can only be recorded on posted invoices.",
        )

    total_p = int(inv.total_paise or 0)
    if total_p > 0 and payload.paid_paise > total_p:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Paid amount cannot exceed invoice total.",
        )

    inv.paid_paise = int(payload.paid_paise)
    if payload.due_date is not None:
        inv.due_date = payload.due_date
    if payload.payment_note is not None:
        inv.payment_note = payload.payment_note.strip() or None

    if inv.paid_paise <= 0:
        inv.payment_status = "UNPAID"
        inv.paid_at = None
    elif total_p > 0 and inv.paid_paise >= total_p:
        inv.payment_status = "PAID"
        inv.paid_at = datetime.now(timezone.utc)
    else:
        inv.payment_status = "PARTIAL"
        inv.paid_at = None

    db.add(inv)
    record_audit_event(
        db,
        event_type="invoice_payment_updated",
        user_id=user.id,
        store_id=user.store_id,
        request=request,
        details={
            "invoice_id": inv.id,
            "payment_status": inv.payment_status,
            "paid_paise": inv.paid_paise,
        },
    )
    db.commit()
    db.refresh(inv)
    return _to_summary(inv)
