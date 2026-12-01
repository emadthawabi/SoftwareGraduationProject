import uuid

import pytest
from fastapi import HTTPException

from app.core import security
from app.core.config import settings
from app.models.office import UserRole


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
    auth = security.get_auth(encoded)
    assert auth.user_id == values["user_id"]
    assert auth.office_id == values["office_id"]
    assert auth.role == UserRole.lawyer
    assert auth.must_change_password is True


@pytest.mark.parametrize("bad", [None, "", "garbage", "tampered"])
def test_bad_tokens_give_401(bad):
    if bad == "tampered":
        bad = token()[0][:-2] + "xx"
    with pytest.raises(HTTPException) as error:
        security.get_auth(bad)
    assert error.value.status_code == 401


def test_expired_token_gives_401(monkeypatch):
    monkeypatch.setattr(settings, "access_token_minutes", -1)
    encoded, _ = token()
    with pytest.raises(HTTPException) as error:
        security.get_auth(encoded)
    assert error.value.status_code == 401


def test_guards():
    auth, _ = token(must_change_password=True)
    with pytest.raises(HTTPException) as error:
        security.require_password_changed(security.get_auth(auth))
    assert error.value.status_code == 403

    lawyer = security.get_auth(token()[0])
    with pytest.raises(HTTPException) as error:
        security.require_admin(lawyer)
    assert error.value.status_code == 403

    admin = security.get_auth(token(role=UserRole.admin)[0])
    assert security.require_admin(admin) is admin
