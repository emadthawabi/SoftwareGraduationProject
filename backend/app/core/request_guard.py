"""The checks every request passes before the app sees it, and the headers every answer gets.

Pure ASGI, so an upload is counted as it arrives and never held in memory. It runs before any login check.
"""
import json
import math
import re
from urllib.parse import parse_qsl, urlsplit

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app.core.config import settings

# The frontend uses style="" attributes, so only styles may be inline. Scripts are all files.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
}
# The API's own help pages (Swagger) load scripts from a CDN; they exist only while developing.
DOCS_PATHS = ("/docs", "/redoc")
# Every path that takes a file.
UPLOAD_PATH = re.compile(r"^/api/(attachments|(matters|clients)/[^/]+/attachments)/?$")
CHANGING = {"POST", "PUT", "PATCH", "DELETE"}

TOO_LARGE = "Request too large"
BAD_TEXT = "Text contains characters that are not allowed"


def upload_limit() -> int:
    return (settings.max_upload_mb + 1) * 1024 * 1024  # one more for the form around the file


def bad_text(text: str) -> bool:
    """A NUL character, or half of a surrogate pair: neither can be stored."""
    if "\x00" in text:
        return True
    try:
        text.encode()
    except UnicodeEncodeError:
        return True
    return False


def bad_json(body: bytes) -> bool:
    """True for JSON with bad text, NaN or Infinity. Anything else that is wrong is left to the app."""
    bad_numbers = []

    def number(text: str) -> float:
        value = float(text)
        if not math.isfinite(value):
            bad_numbers.append(text)
        return value

    try:
        data = json.loads(body, parse_float=number, parse_constant=number)
    except UnicodeDecodeError:
        return True
    except (ValueError, RecursionError):
        return False
    todo = [data]  # a loop, not recursion: the nesting is the sender's choice
    while todo:
        value = todo.pop()
        if isinstance(value, str):
            if bad_text(value):
                return True
        elif isinstance(value, dict):
            todo.extend(value)
            todo.extend(value.values())
        elif isinstance(value, list):
            todo.extend(value)
    return bool(bad_numbers)


def from_another_site(method: str, headers: Headers) -> bool:
    """A browser sends Origin with every change; scripts and tests may send none."""
    origin = headers.get("origin")
    if method not in CHANGING or origin is None:
        return False
    return urlsplit(origin).netloc.lower() != headers.get("host", "").lower()


class RequestGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path, started = scope["path"], False

        async def send_with_headers(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                add_headers(MutableHeaders(scope=message), path)
            await send(message)

        try:
            await self.check(scope, receive, send_with_headers)
        except Exception:
            if not started:
                response = JSONResponse({"detail": "Internal server error"}, status_code=500)
                await response(scope, receive, send_with_headers)
            raise  # so that the server still logs it

    async def check(self, scope, receive, send):
        async def refuse(status: int, detail: str):
            await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

        headers, method, path = Headers(scope=scope), scope["method"], scope["path"]
        if from_another_site(method, headers):
            return await refuse(403, "Request from another site was refused")
        query = scope["query_string"].decode("latin-1")
        if any("\x00" in part for pair in parse_qsl(query, keep_blank_values=True) for part in pair):
            return await refuse(422, BAD_TEXT)

        is_upload = method == "POST" and UPLOAD_PATH.match(path) is not None
        limit = upload_limit() if is_upload else settings.max_json_kb * 1024
        declared = headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            return await refuse(413, TOO_LARGE)

        if is_upload:
            return await self.app(scope, counted(receive, limit), send)

        # Other bodies are small: read them whole, look at them, then hand them on.
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return  # the sender left
            chunks.append(message.get("body", b""))
            size += len(chunks[-1])
            if size > limit:
                return await refuse(413, TOO_LARGE)
            if not message.get("more_body"):
                break
        body = b"".join(chunks)
        content_type = headers.get("content-type", "").split(";")[0].strip().lower()
        is_json = content_type in ("", "application/json") or content_type.endswith("+json")
        if body and is_json and bad_json(body):
            return await refuse(422, BAD_TEXT)

        given = False

        async def replay():
            nonlocal given
            if given:
                return await receive()
            given = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)


def counted(receive, limit: int):
    """Count an upload's bytes as they arrive: Content-Length can be missing or untrue."""
    size = 0

    async def counting():
        nonlocal size
        message = await receive()
        size += len(message.get("body", b""))
        if size > limit:
            raise HTTPException(413, TOO_LARGE)  # FastAPI passes this through its form parser
        return message

    return counting


def add_headers(headers: MutableHeaders, path: str) -> None:
    for name, value in SECURITY_HEADERS.items():
        if name == "Content-Security-Policy" and settings.docs_enabled and path.startswith(DOCS_PATHS):
            continue
        headers.setdefault(name, value)  # keep what an endpoint already set
    if path.startswith("/api/"):
        headers.setdefault("Cache-Control", "no-store")
    if settings.cookie_secure:
        headers.setdefault("Strict-Transport-Security", "max-age=31536000")
