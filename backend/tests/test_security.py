import threading
import time
import uuid

import jwt
import pytest
from fastapi import HTTPException

from app.core import security
from app.core.config import settings
from app.models.office import UserRole
from tests.conftest import new_client


def token(**overrides):
    values = dict(user_id=uuid.uuid4(), office_id=uuid.uuid4(), role=UserRole.lawyer,
                  session_id=uuid.uuid4(), must_change_password=False)
    values.update(overrides)
    return security.create_access_token(**values), values


def test_password_hash_is_argon2id_and_verifies():
    hashed = security.hash_password("secret-123")
    assert hashed.startswith("$argon2id$")
    assert security.verify_password(hashed, "secret-123")
    assert not security.verify_password(hashed, "wrong")
    assert not security.verify_password("not-a-hash", "secret-123")


def test_refresh_token_is_random_and_hashed():
    first, second = security.new_refresh_token(), security.new_refresh_token()
    assert first != second
    assert len(security.hash_token(first)) == 64
    assert security.hash_token(first) == security.hash_token(first)


def test_access_token_round_trip():
    encoded, values = token(must_change_password=True)
    auth = security.read_token(encoded)
    assert auth.user_id == values["user_id"]
    assert auth.office_id == values["office_id"]
    assert auth.role == UserRole.lawyer
    assert auth.must_change_password is True


@pytest.mark.parametrize("bad", [None, "", "garbage", "tampered"])
def test_bad_tokens_give_401(bad):
    if bad == "tampered":
        bad = token()[0][:-2] + "xx"
    with pytest.raises(HTTPException) as error:
        security.read_token(bad)
    assert error.value.status_code == 401


def test_expired_token_gives_401(monkeypatch):
    monkeypatch.setattr(settings, "access_token_minutes", -1)
    encoded, _ = token()
    with pytest.raises(HTTPException) as error:
        security.read_token(encoded)
    assert error.value.status_code == 401


def test_guards():
    auth, _ = token(must_change_password=True)
    with pytest.raises(HTTPException) as error:
        security.require_password_changed(security.read_token(auth))
    assert error.value.status_code == 403

    lawyer = security.read_token(token()[0])
    with pytest.raises(HTTPException) as error:
        security.require_admin(lawyer)
    assert error.value.status_code == 403

    admin = security.read_token(token(role=UserRole.admin)[0])
    assert security.require_admin(admin) is admin


def test_signed_token_with_wrong_types_gives_401(seed):
    payload = jwt.decode(token()[0], settings.jwt_secret, algorithms=["HS256"])
    for claim in ("sid", "sub", "office"):
        bad = jwt.encode({**payload, claim: 12}, settings.jwt_secret, algorithm="HS256")
        client = new_client()
        client.cookies.set(security.ACCESS_COOKIE, bad)
        assert client.get("/api/auth/me").status_code == 401


def test_password_checks_run_a_few_at_a_time(monkeypatch):
    running, most = 0, 0
    lock = threading.Lock()

    class SlowHasher:
        def verify(self, _hash, _password):
            nonlocal running, most
            with lock:
                running += 1
                most = max(most, running)
            time.sleep(0.02)
            with lock:
                running -= 1
            return True

    monkeypatch.setattr(security, "_hasher", SlowHasher())
    threads = [threading.Thread(target=security.verify_password, args=("h", "p")) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert most == settings.password_checks_at_once
