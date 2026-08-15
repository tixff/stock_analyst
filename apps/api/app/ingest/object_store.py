"""Object storage for annual-report PDFs — MinIO or local filesystem."""

from __future__ import annotations

import logging
from pathlib import Path

from app.config import get_settings

logger = logging.getLogger(__name__)


class ObjectStore:
    def put_bytes(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        raise NotImplementedError

    def get_bytes(self, uri: str) -> bytes | None:
        raise NotImplementedError


class LocalObjectStore(ObjectStore):
    def __init__(self, root: Path | None = None) -> None:
        settings = get_settings()
        self.root = root or Path(settings.object_store_local_root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"file://{path.resolve()}"

    def get_bytes(self, uri: str) -> bytes | None:
        if uri.startswith("file://"):
            path = Path(uri[7:])
            if path.exists():
                return path.read_bytes()
        return None


class MinioObjectStore(ObjectStore):
    def __init__(self) -> None:
        from minio import Minio

        settings = get_settings()
        endpoint = settings.s3_endpoint.replace("http://", "").replace("https://", "")
        secure = settings.s3_endpoint.startswith("https://")
        self.client = Minio(
            endpoint,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            secure=secure,
        )
        self.bucket = settings.s3_bucket
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        from io import BytesIO

        self.client.put_object(
            self.bucket,
            key,
            BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return f"s3://{self.bucket}/{key}"

    def get_bytes(self, uri: str) -> bytes | None:
        if not uri.startswith("s3://"):
            return None
        rest = uri[5:]
        bucket, _, key = rest.partition("/")
        try:
            resp = self.client.get_object(bucket, key)
            return resp.read()
        except Exception as exc:  # noqa: BLE001
            logger.warning("minio get failed %s: %s", uri, exc)
            return None


def get_object_store() -> ObjectStore:
    settings = get_settings()
    if settings.object_store == "minio":
        try:
            return MinioObjectStore()
        except Exception as exc:  # noqa: BLE001
            logger.warning("MinIO unavailable (%s); falling back to local object store", exc)
    return LocalObjectStore()
