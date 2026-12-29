"""Attachment files on disk: <storage_dir>/<office_id>/<attachment_id>.

The uploaded file name is never used on disk, so it cannot point outside the folder.
"""
import hashlib
import os
import re
import shutil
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
# The first bytes each type must have. .docx and .xlsx are ZIP files, .doc and .xls are OLE files.
ZIP, OLE = b"PK\x03\x04", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MAGIC = {
    "application/pdf": b"%PDF-",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "application/msword": OLE,
    "application/vnd.ms-excel": OLE,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ZIP,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ZIP,
}
HEIC_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs", b"mif1", b"msf1"}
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


def starts_like(mime_type: str, head: bytes) -> bool:
    """Do the first bytes fit the type? A .txt has none: save() refuses NUL bytes in it."""
    if mime_type == "image/webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if mime_type == "image/heic":
        return head[4:8] == b"ftyp" and head[8:12] in HEIC_BRANDS
    return head.startswith(MAGIC.get(mime_type, b""))


def save(source: BinaryIO, office_id: uuid.UUID, attachment_id: uuid.UUID, mime_type: str,
         office_room: int) -> Stored:
    """Write the file, or raise UploadError and leave nothing. office_room: bytes the office may still use."""
    limit = settings.max_upload_mb * 1024 * 1024
    folder = root() / str(office_id)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / str(attachment_id)
    partial = folder / f".{attachment_id}.part"
    digest, size = hashlib.sha256(), 0
    disk_room = shutil.disk_usage(folder).free - settings.min_free_disk_mb * 1024 * 1024
    wrong_content = UploadError(415, "The file content does not match its type")
    try:
        with partial.open("wb") as out:
            while chunk := source.read(CHUNK):
                if size == 0 and not starts_like(mime_type, chunk):
                    raise wrong_content
                # Text in any encoding (older Arabic files are not UTF-8), but no program or image.
                if mime_type == "text/plain" and b"\0" in chunk:
                    raise wrong_content
                size += len(chunk)
                if size > limit:
                    raise UploadError(413, f"File is larger than {settings.max_upload_mb} MB")
                if size > office_room:
                    raise UploadError(413, "The office has no storage space left")
                if size > disk_room:
                    raise UploadError(507, "The server is out of storage space")
                digest.update(chunk)
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())  # on the disk before the database says it exists
        if size == 0:
            raise UploadError(422, "File is empty")
        partial.replace(final)
    finally:
        partial.unlink(missing_ok=True)
    return Stored(f"{office_id}/{attachment_id}", size, digest.hexdigest())


def remove(storage_key: str) -> None:
    path_of(storage_key).unlink(missing_ok=True)
