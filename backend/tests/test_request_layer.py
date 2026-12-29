"""What every request passes: size limits, bad text, other sites, headers and error answers."""
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DataError

from app.core.config import settings
from tests.conftest import BASE_URL, PASSWORD

JSON = {"Content-Type": "application/json"}
LOGIN = "/api/auth/login"


def big(size):
    return b'{"email":"' + b"a" * size + b'"}'


def chunks(data):  # sent without a Content-Length, so only counting can stop it
    yield data


@pytest.mark.parametrize("url", [LOGIN, "/api/clients"])
def test_large_json_is_refused_before_the_login_check(anon, url):
    for content in (big(2 * 1024 * 1024), chunks(big(2 * 1024 * 1024))):
        response = anon.post(url, content=content, headers=JSON)
        assert response.status_code == 413, response.text[:200]
        assert response.json() == {"detail": "Request too large"}
        assert response.headers["x-content-type-options"] == "nosniff"


def test_the_json_limit_is_a_setting(anon, monkeypatch):
    assert anon.post(LOGIN, content=big(3000), headers=JSON).status_code == 422
    monkeypatch.setattr(settings, "max_json_kb", 2)
    assert anon.post(LOGIN, content=big(3000), headers=JSON).status_code == 413


@pytest.mark.parametrize("url", ["/api/attachments", "/api/matters/x/attachments", "/api/clients/x/attachments"])
def test_uploads_have_their_own_limit(lawyer_client, monkeypatch, url):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    header = {"Content-Type": "multipart/form-data; boundary=b"}
    body = (b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n%PDF-'
            + b"x" * (3 * 1024 * 1024) + b"\r\n--b--\r\n")
    for content in (body, chunks(body)):
        response = lawyer_client.post(url, content=content, headers=header)
        assert response.status_code == 413 and response.json() == {"detail": "Request too large"}, response.text


def test_an_upload_larger_than_the_json_limit_still_works(lawyer_client):
    files = {"file": ("a.pdf", b"%PDF-" + b"x" * (2 * 1024 * 1024), "application/pdf")}
    assert lawyer_client.post("/api/attachments", files=files).status_code == 201


@pytest.mark.parametrize("body", [
    '{"email": NaN}', '{"email": -Infinity}', '{"email": 1e999}',
    '{"email": "a@b.co", "password": "\\ud800"}', '{"email": "\\ud800", "password": "x"}',
    '{"email": "a\\u0000b@c.co", "password": "x"}', '{"a": [{"b\\u0000": 1}]}',
])
def test_text_and_numbers_that_cannot_be_stored_give_422(anon, body):
    response = anon.post(LOGIN, content=body, headers=JSON)
    assert response.status_code == 422, response.text
    assert response.json() == {"detail": "Text contains characters that are not allowed"}


def test_nul_in_the_query_string_gives_422(lawyer_client):
    for url in ("/api/clients?q=a%00b", "/api/search?q=%00", "/api/clients?%00=1"):
        assert lawyer_client.get(url).status_code == 422, url
    assert lawyer_client.get("/api/clients?q=a%20b").status_code == 200


def test_a_422_never_repeats_what_was_typed(anon):
    response = anon.post(LOGIN, json={"password": "my-secret-password"})
    assert response.status_code == 422
    assert "my-secret-password" not in response.text
    assert all(set(error) == {"loc", "msg", "type"} for error in response.json()["detail"])


@pytest.mark.parametrize("url", [
    "/api/clients?offset=1000001", "/api/clients?offset=" + "9" * 25, "/api/users?offset=" + "9" * 25,
    "/api/audit?to=9999-12-31", "/api/audit?from=0001-01-01",
    "/api/sessions?from=9999-12-31T23:59:00-10:00",
])
def test_values_at_the_ends_of_the_range_give_422(admin_client, url):
    response = admin_client.get(url)
    assert response.status_code == 422, response.text


def test_dates_must_be_between_1900_and_2200(admin_client):
    case = admin_client.post("/api/cases", json={"title": "t", "internal_no": "R-1"}).json()
    stage = admin_client.post(f"/api/cases/{case['id']}/stages", json={"level": "first_instance"}).json()
    calls = [
        (f"/api/stages/{stage['id']}/sessions", {"scheduled_at": "0001-01-01T00:00:00+14:00"}),
        (f"/api/stages/{stage['id']}/sessions", {"scheduled_at": "9999-12-31T23:59:00-10:00"}),
        (f"/api/stages/{stage['id']}/judgments", {"kind": "judgment", "issued_on": "9999-12-31"}),
        (f"/api/matters/{case['id']}/deadlines", {"kind": "appeal", "starts_on": "9999-12-31", "duration_days": 30}),
    ]
    for url, body in calls:
        response = admin_client.post(url, json=body)
        assert response.status_code == 422, f"{url} {body}: {response.text}"


def test_only_our_own_site_may_change_things(admin_client):
    body = {"name": "x", "type": "individual"}
    for origin in ("https://evil.example", "https://testserver.evil.example", "null"):
        response = admin_client.post("/api/clients", json=body, headers={"Origin": origin})
        assert response.status_code == 403, origin
        assert response.json() == {"detail": "Request from another site was refused"}
    assert admin_client.post("/api/clients", json=body, headers={"Origin": BASE_URL}).status_code == 201
    assert admin_client.get("/api/clients", headers={"Origin": "https://evil.example"}).status_code == 200


def test_api_answers_are_not_stored_and_https_is_remembered(anon, monkeypatch):
    for url in ("/api/health", "/api/clients", "/api/nope"):  # 200, 401, 404
        headers = anon.get(url).headers
        assert headers["cache-control"] == "no-store", url
        assert headers["strict-transport-security"] == "max-age=31536000", url
    assert anon.get("/js/02-core.js").headers["cache-control"] == "no-cache"
    monkeypatch.setattr(settings, "cookie_secure", False)
    assert "strict-transport-security" not in anon.get("/api/health").headers


def failing_audit_log(monkeypatch, error):
    def fail(*args):
        raise error

    monkeypatch.setattr("app.api.audit.rows_out", fail)
    from app.main import app

    client = TestClient(app, base_url=BASE_URL, raise_server_exceptions=False)
    assert client.post(LOGIN, json={"email": "admin@example.com", "password": PASSWORD}).status_code == 200
    return client.get("/api/audit")


def test_an_unexpected_error_still_has_the_headers(seed, monkeypatch):
    response = failing_audit_log(monkeypatch, RuntimeError("secret detail"))
    assert response.status_code == 500 and response.json() == {"detail": "Internal server error"}
    assert response.headers["x-frame-options"] == "DENY"
    assert "content-security-policy" in response.headers


def test_a_value_the_database_cannot_hold_gives_422(seed, monkeypatch):
    response = failing_audit_log(monkeypatch, DataError("select", {}, Exception("out of range")))
    assert response.status_code == 422 and response.json() == {"detail": "Some of the values are not valid"}


def test_a_deadlock_asks_to_try_again(seed, monkeypatch):
    from sqlalchemy.exc import OperationalError

    cause = Exception("deadlock detected")
    cause.sqlstate = "40P01"
    assert failing_audit_log(monkeypatch, OperationalError("update", {}, cause)).status_code == 409


def test_database_errors_do_not_show_the_values(db_session, caplog):
    from app.db.session import engine

    with pytest.raises(Exception) as error, caplog.at_level(logging.DEBUG):
        db_session.execute(text("SELECT * FROM no_such_table WHERE x = :x"), {"x": "client-secret"})
    db_session.rollback()
    assert engine.hide_parameters
    assert "client-secret" not in str(error.value)


def test_the_api_help_pages_are_off_unless_asked_for(anon):
    for url in ("/docs", "/redoc", "/openapi.json"):
        response = anon.get(url)
        assert response.status_code == 404 and "content-security-policy" in response.headers, url
    from app.main import app

    assert "/api/health" in app.openapi()["paths"]
