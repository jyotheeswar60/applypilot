"""Secure document storage abstraction (Local filesystem & Supabase Storage)."""

from __future__ import annotations

import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or f"file_{uuid.uuid4().hex[:8]}"


class StorageBackend(ABC):
    @abstractmethod
    def save_bytes(self, *, user_id: str, category: str, filename: str, content: bytes, content_type: str) -> str:
        """Persist bytes and return an opaque storage key/URL."""

    @abstractmethod
    def read_bytes(self, storage_ref: str) -> bytes:
        """Read bytes back from storage."""

    @abstractmethod
    def delete(self, storage_ref: str) -> None:
        """Delete a stored object if it exists."""


class LocalStorageBackend(StorageBackend):
    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, relative_key: str) -> Path:
        target = (self.root / relative_key).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError("Invalid storage path traversal attempt")
        return target

    def save_bytes(self, *, user_id: str, category: str, filename: str, content: bytes, content_type: str) -> str:
        safe_name = sanitize_filename(filename)
        unique_name = f"{uuid.uuid4().hex}_{safe_name}"
        rel_key = f"{sanitize_filename(user_id)}/{sanitize_filename(category)}/{unique_name}"
        dest = self._resolve_safe(rel_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        return f"local://{rel_key}"

    def read_bytes(self, storage_ref: str) -> bytes:
        rel_key = storage_ref.removeprefix("local://")
        path = self._resolve_safe(rel_key)
        if not path.exists():
            raise FileNotFoundError(f"Stored file not found: {rel_key}")
        return path.read_bytes()

    def delete(self, storage_ref: str) -> None:
        if not storage_ref or not storage_ref.startswith("local://"):
            return
        rel_key = storage_ref.removeprefix("local://")
        try:
            path = self._resolve_safe(rel_key)
            if path.exists():
                path.unlink()
        except Exception as exc:
            logger.warning("Failed to delete local object: %s", exc)


class SupabaseStorageBackend(StorageBackend):
    def __init__(self, supabase_url: str, service_role_key: str, bucket: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.service_role_key = service_role_key
        self.bucket = bucket

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def save_bytes(self, *, user_id: str, category: str, filename: str, content: bytes, content_type: str) -> str:
        safe_name = sanitize_filename(filename)
        object_path = f"{sanitize_filename(user_id)}/{sanitize_filename(category)}/{uuid.uuid4().hex}_{safe_name}"
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=self._headers(content_type), content=content)
            resp.raise_for_status()
        return f"supabase://{self.bucket}/{object_path}"

    def read_bytes(self, storage_ref: str) -> bytes:
        path = storage_ref.removeprefix("supabase://")
        url = f"{self.base_url}/storage/v1/object/authenticated/{path}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url, headers=self._headers())
            resp.raise_for_status()
            return resp.content

    def delete(self, storage_ref: str) -> None:
        if not storage_ref or not storage_ref.startswith("supabase://"):
            return
        path = storage_ref.removeprefix("supabase://")
        url = f"{self.base_url}/storage/v1/object/{path}"
        try:
            with httpx.Client(timeout=15.0) as client:
                client.delete(url, headers=self._headers())
        except Exception as exc:
            logger.warning("Failed to delete Supabase object: %s", exc)


def get_storage() -> StorageBackend:
    settings = get_settings()
    if (
        settings.storage_backend.lower() == "supabase"
        and settings.supabase_url
        and settings.supabase_service_role_key
    ):
        return SupabaseStorageBackend(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            bucket=settings.supabase_storage_bucket,
        )
    return LocalStorageBackend(settings.local_storage_dir)
