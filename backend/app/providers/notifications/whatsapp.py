"""WhatsApp Cloud API signature verification, media download, and invoice intake."""

from __future__ import annotations

import hashlib
import hmac
from typing import Optional, Tuple

import httpx


def verify_whatsapp_signature(raw_body: bytes, signature_header: Optional[str], app_secret: str) -> bool:
    """Verify Meta X-Hub-Signature-256 HMAC-SHA256 signature."""
    secret = (app_secret or "").strip()
    if not secret or not signature_header:
        return False
    sig = signature_header.strip()
    if not sig.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def download_whatsapp_media(
    *,
    media_id: str,
    access_token: str,
    api_version: str = "v21.0",
    timeout_seconds: int = 15,
) -> Tuple[bytes, str]:
    """Resolve media URL from WhatsApp Graph API and download image/PDF bytes."""
    headers = {"Authorization": f"Bearer {access_token.strip()}"}
    meta_url = f"https://graph.facebook.com/{api_version}/{media_id}"
    with httpx.Client(timeout=timeout_seconds) as client:
        meta_res = client.get(meta_url, headers=headers)
        meta_res.raise_for_status()
        meta_json = meta_res.json()
        download_url = str(meta_json.get("url") or "").strip()
        mime_type = str(meta_json.get("mime_type") or "image/jpeg").split(";")[0].strip().lower()
        if not download_url:
            raise ValueError("WhatsApp media metadata missing download URL.")
        file_res = client.get(download_url, headers=headers)
        file_res.raise_for_status()
        return file_res.content, mime_type
