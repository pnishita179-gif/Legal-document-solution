"""File storage on the local disk (a Docker volume in deployment).

Originals are written once and never modified. Downloads use short-lived links signed with the server secret.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path
from urllib.parse import quote

from app.core.config import settings


class FileStorage:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("Invalid storage key")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        if p.exists():
            raise FileExistsError("Originals are immutable")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()

    def presigned_url(self, key: str, filename: str) -> str:
        exp = int(time.time()) + settings.DOWNLOAD_URL_SECONDS
        return f"{settings.API_PREFIX}/files/download?key={quote(key)}&exp={exp}&sig={sign_download(key, exp)}"


def sign_download(key: str, exp: int) -> str:
    return hmac.new(settings.JWT_SECRET.encode(), f"{key}:{exp}".encode(), hashlib.sha256).hexdigest()


_storage: FileStorage | None = None


def get_storage() -> FileStorage:
    global _storage
    if _storage is None:
        _storage = FileStorage(settings.STORAGE_DIR)
    return _storage
