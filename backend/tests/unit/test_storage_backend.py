"""Unit tests for the pluggable invoice StorageBackend abstraction."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.config import Settings
from app.services.storage import (
    LocalStorageBackend,
    S3StorageBackend,
    get_storage_backend,
    safe_storage_filename,
)


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, io.BytesIO]:
        if (Bucket, Key) not in self.objects:
            raise KeyError(Key)
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)][0])}

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, int]:
        if (Bucket, Key) not in self.objects:
            raise KeyError(Key)
        return {"ContentLength": len(self.objects[(Bucket, Key)][0])}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)


def test_local_storage_backend_roundtrip_and_traversal_guard(tmp_path: Path) -> None:
    backend = LocalStorageBackend(tmp_path)
    key = backend.put_bytes("INV-20261210-ABCD1234.jpg", b"jpeg-bytes", "image/jpeg")
    assert key == "INV-20261210-ABCD1234.jpg"
    assert backend.exists(key) is True
    assert backend.get_bytes(key) == b"jpeg-bytes"

    backend.delete(key)
    assert backend.exists(key) is False

    for bad_name in ("../secret.txt", "nested/file.jpg", "..\\evil.png", ""):
        with pytest.raises(HTTPException) as exc_info:
            safe_storage_filename(bad_name)
        assert exc_info.value.status_code == 403


def test_s3_storage_backend_roundtrip_with_mock_client() -> None:
    fake_client = _FakeS3Client()
    backend = S3StorageBackend(
        bucket="kiranaiq-invoices",
        prefix="v2/invoices",
        client=fake_client,
    )
    key = backend.put_bytes("INV-001.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")
    assert key == "INV-001.pdf"
    assert ("kiranaiq-invoices", "v2/invoices/INV-001.pdf") in fake_client.objects
    assert backend.exists("INV-001.pdf") is True
    assert backend.get_bytes("INV-001.pdf") == b"%PDF-1.4\n%%EOF"

    backend.delete("INV-001.pdf")
    assert backend.exists("INV-001.pdf") is False


def test_s3_storage_backend_requires_bucket_name() -> None:
    with pytest.raises(RuntimeError, match="S3_BUCKET"):
        S3StorageBackend(bucket="   ", client=_FakeS3Client())


def test_get_storage_backend_defaults_to_local(tmp_path: Path) -> None:
    cfg = Settings(v2_storage_dir=str(tmp_path))
    backend = get_storage_backend(cfg)
    assert isinstance(backend, LocalStorageBackend)
