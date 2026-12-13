"""Attachment files on disk: <storage_dir>/<office_id>/<attachment_id>.

The uploaded file name is never used on disk, so it cannot point outside the folder.
"""
import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from app.core.config import settings

CHUNK = 1024 * 1024

# The server decides the type from the extension; the browser's claimed type is not trusted.
ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
}
EXTENSION_OF = {mime: ext for ext, mime in reversed(list(ALLOWED_TYPES.items()))}
PREVIEWABLE = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class UploadError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class Stored:
    storage_key: str
    size_bytes: int
    sha256: str


def clean_name(name: str | None) -> str:
    """Keep only the last part of a path, drop control characters, limit to 255 characters."""
    name = CONTROL.sub("", (name or "").replace("\\", "/")).split("/")[-1].strip()
    if len(name) > 255:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:255 - len(ext) - 1] + dot + ext) if dot and len(ext) <= 10 else name[:255]
    return name


def mime_type_of(file_name: str) -> str:
    mime = ALLOWED_TYPES.get(PurePosixPath(file_name.lower()).suffix)
    if mime is None:
        raise UploadError(415, "Allowed files: PDF, images, Word, Excel and text")
    return mime


def download_name(name: str, mime_type: str) -> str:
    extension = EXTENSION_OF.get(mime_type, "")
    return name if name.lower().endswith(extension) else name + extension


def root() -> Path:
    return Path(settings.storage_dir).resolve()


def path_of(storage_key: str) -> Path:
    base = root()
    path = (base / storage_key).resolve()
    if base not in path.parents:
        raise ValueError("storage key outside the storage folder")
    return path


def save(source: BinaryIO, office_id: uuid.UUID, attachment_id: uuid.UUID) -> Stored:
    limit = settings.max_upload_mb * 1024 * 1024
    folder = root() / str(office_id)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / str(attachment_id)
    partial = folder / f".{attachment_id}.part"
    digest, size = hashlib.sha256(), 0
    try:
        with partial.open("wb") as out:
            while chunk := source.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise UploadError(413, f"File is larger than {settings.max_upload_mb} MB")
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise UploadError(422, "File is empty")
        partial.replace(final)
    finally:
        partial.unlink(missing_ok=True)
    return Stored(f"{office_id}/{attachment_id}", size, digest.hexdigest())


def remove(storage_key: str) -> None:
    path_of(storage_key).unlink(missing_ok=True)
