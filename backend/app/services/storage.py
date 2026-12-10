"""Pluggable invoice media storage backend (local disk default, optional S3/R2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Protocol

from fastapi import HTTPException, status

from app.core.config import Settings, get_settings


class StorageBackend(Protocol):
    """Abstract storage interface for invoice media files."""

    def put_bytes(
        self, filename: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        """Persist bytes under ``filename`` and return the stored key."""

    def get_bytes(self, filename: str) -> bytes:
        """Read and return bytes for ``filename``."""

    def exists(self, filename: str) -> bool:
        """Return True if ``filename`` exists in storage."""

    def delete(self, filename: str) -> None:
        """Remove ``filename`` from storage if it exists."""


def safe_storage_filename(relative_filename: str) -> str:
    """Normalize a relative filename and reject path traversal attempts."""
    cleaned = relative_filename.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or cleaned in (".", ".."):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid invoice image path.",
        )
    return Path(cleaned).name


class LocalStorageBackend:
    """Store invoice files on the local filesystem inside ``storage_dir``."""

    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = storage_dir.resolve()

    def resolve_path(self, relative_filename: str) -> Path:
        candidate = (self.storage_dir / Path(relative_filename).name).resolve()
        if not candidate.is_relative_to(self.storage_dir):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid invoice image path.",
            )
        return candidate

    def put_bytes(
        self, filename: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        target = self.resolve_path(filename)
        target.write_bytes(data)
        return target.name

    def get_bytes(self, filename: str) -> bytes:
        target = self.resolve_path(filename)
        if not target.is_file():
            raise FileNotFoundError(f"Stored invoice image not found: {filename}")
        return target.read_bytes()

    def exists(self, filename: str) -> bool:
        return self.resolve_path(filename).is_file()

    def delete(self, filename: str) -> None:
        self.resolve_path(filename).unlink(missing_ok=True)


class S3StorageBackend:
    """Store invoice files in an S3-compatible bucket (AWS S3, Cloudflare R2, MinIO)."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str = "",
        region_name: str = "auto",
        access_key_id: str = "",
        secret_access_key: str = "",
        prefix: str = "invoices",
        client: Optional[Any] = None,
    ) -> None:
        if not bucket.strip():
            raise RuntimeError("S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        self.bucket = bucket.strip()
        self.prefix = prefix.strip("/")
        if client is not None:
            self.client = client
        else:
            try:
                import boto3  # type: ignore[import-not-found]
            except ImportError as exc:
                raise RuntimeError(
                    "boto3 is required when STORAGE_BACKEND=s3."
                ) from exc
            kwargs: dict[str, Any] = {"region_name": region_name or "auto"}
            if endpoint_url.strip():
                kwargs["endpoint_url"] = endpoint_url.strip()
            if access_key_id.strip() and secret_access_key.strip():
                kwargs["aws_access_key_id"] = access_key_id.strip()
                kwargs["aws_secret_access_key"] = secret_access_key.strip()
            self.client = boto3.client("s3", **kwargs)

    def _object_key(self, filename: str) -> str:
        safe_name = safe_storage_filename(filename)
        return f"{self.prefix}/{safe_name}" if self.prefix else safe_name

    def put_bytes(
        self, filename: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        key = self._object_key(filename)
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return safe_storage_filename(filename)

    def get_bytes(self, filename: str) -> bytes:
        key = self._object_key(filename)
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read()

    def exists(self, filename: str) -> bool:
        key = self._object_key(filename)
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def delete(self, filename: str) -> None:
        key = self._object_key(filename)
        self.client.delete_object(Bucket=self.bucket, Key=key)


def get_storage_backend(settings: Optional[Settings] = None) -> StorageBackend:
    """Return the configured StorageBackend (local disk by default)."""
    cfg = settings or get_settings()
    backend_kind = (cfg.storage_backend or "local").strip().lower()
    if backend_kind == "s3":
        return S3StorageBackend(
            bucket=cfg.s3_bucket,
            endpoint_url=cfg.s3_endpoint_url,
            region_name=cfg.s3_region,
            access_key_id=cfg.s3_access_key_id,
            secret_access_key=cfg.s3_secret_access_key,
            prefix=cfg.s3_prefix,
        )
    return LocalStorageBackend(cfg.storage_path)
