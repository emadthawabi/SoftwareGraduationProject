"""The six-digit codes of phone apps like Google Authenticator (TOTP, RFC 6238)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def current_step() -> int:
    return int(time.time()) // STEP_SECONDS


def matching_step(secret: str, code: str, after: int) -> int | None:
    """The time step of a right code, or None. The one before and after are accepted too, because
    clocks differ; `after` is the last step used, so nobody can use a code a second time."""
    now, found = current_step(), None
    for step in (now - 1, now, now + 1):
        if hmac.compare_digest(code_at(secret, step).encode(), code.encode()) and step > after:
            found = step
    return found


def setup_address(secret: str, email: str) -> str:
    return f"otpauth://totp/{quote('Legal office owner')}:{quote(email)}?secret={secret}&issuer={quote('Legal office owner')}"
