"""WhatsApp Cloud API webhook routes for optional invoice intake."""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db
from app.core.config import Settings
from app.models import Invoice, Store, User
from app.providers.notifications.whatsapp import download_whatsapp_media, verify_whatsapp_signature
from app.services.invoice_intake import detect_valid_image_mime, ingest_invoice_bytes
from app.services.scan_worker import scan_invoice_by_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/webhooks/whatsapp", tags=["whatsapp"])


@router.get("")
def verify_whatsapp_webhook(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
    cfg: Settings = Depends(get_app_settings),
) -> Response:
    if not cfg.whatsapp_verify_token.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WhatsApp webhook verify token is not configured.",
        )
    if hub_mode == "subscribe" and hub_verify_token == cfg.whatsapp_verify_token.strip():
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid WhatsApp verify token.")


@router.post("")
async def receive_whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: Optional[str] = Header(default=None, alias="X-Hub-Signature-256"),
    db: Session = Depends(get_db),
    cfg: Settings = Depends(get_app_settings),
) -> dict[str, object]:
    if not cfg.whatsapp_enabled:
        return {"status": "ignored", "reason": "whatsapp_disabled"}

    raw_body = await request.body()
    if cfg.whatsapp_app_secret.strip():
        if not verify_whatsapp_signature(raw_body, x_hub_signature_256, cfg.whatsapp_app_secret):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid WhatsApp webhook signature.")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON.") from exc

    ingested_ids: list[int] = []
    skipped_duplicates = 0

    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                msg_id = str(msg.get("id") or "").strip()
                msg_type = str(msg.get("type") or "").strip().lower()
                if not msg_id or msg_type not in ("image", "document"):
                    continue

                # Message-level deduplication
                existing = db.scalar(
                    select(Invoice).where(Invoice.source == "WHATSAPP", Invoice.source_ref == msg_id)
                )
                if existing is not None:
                    skipped_duplicates += 1
                    continue

                media_obj = msg.get(msg_type) or {}
                media_id = str(media_obj.get("id") or "").strip()
                if not media_id or not cfg.whatsapp_access_token.strip():
                    continue

                try:
                    raw_bytes, _ = download_whatsapp_media(
                        media_id=media_id,
                        access_token=cfg.whatsapp_access_token,
                        api_version=cfg.whatsapp_api_version,
                    )
                    validated_mime = detect_valid_image_mime(raw_bytes)
                except Exception as exc:
                    logger.warning("WhatsApp media fetch/validation skipped (%s): %s", msg_id, type(exc).__name__)
                    continue

                # Resolve first active store if single-tenant or matched owner
                store_id = db.scalar(
                    select(Store.id).where(Store.is_active.is_(True)).order_by(Store.id.asc()).limit(1)
                )
                if store_id is None:
                    owner = db.scalar(select(User).order_by(User.id.asc()).limit(1))
                    store_id = owner.store_id if owner else None

                inv = ingest_invoice_bytes(
                    db,
                    storage_dir=cfg.storage_path,
                    raw_bytes=raw_bytes,
                    mime_type=validated_mime,
                    source="WHATSAPP",
                    source_ref=msg_id,
                    store_id=store_id,
                )
                ingested_ids.append(inv.id)
                background_tasks.add_task(
                    scan_invoice_by_id,
                    session_factory=request.app.state.session_factory,
                    storage_dir=cfg.storage_path,
                    extractor=request.app.state.extractor,
                    invoice_id=inv.id,
                )

    return {
        "status": "ok",
        "ingested_invoice_ids": ingested_ids,
        "skipped_duplicates": skipped_duplicates,
    }
