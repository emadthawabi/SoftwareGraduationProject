"""The log helps to find problems without holding client data."""
import logging

import pytest

from app.core.config import settings


@pytest.fixture
def lines(caplog):
    logging.getLogger("app").propagate = True
    caplog.set_level(logging.INFO, logger="app")
    return lambda: [r.getMessage() for r in caplog.records if r.name == "app.requests"]


def test_a_normal_request_is_not_logged(admin_client, lines):
    admin_client.get("/api/clients?q=secret-name")
    assert lines() == []


def test_a_refused_request_names_only_the_route(lawyer_client, lines, seed):
    lawyer_client.post(f"/api/users/{seed['admin'].id}/deactivate")
    [line] = lines()
    assert line.startswith("refused: POST ") and "{user_id}" in line and "-> 403" in line
    assert str(seed["admin"].id) not in line


def test_a_slow_request_is_logged_without_the_search_words(admin_client, lines, monkeypatch):
    monkeypatch.setattr(settings, "slow_request_seconds", 0)
    admin_client.get("/api/clients?q=secret-name")
    assert any("slow: GET" in line for line in lines())
    assert "secret-name" not in " ".join(lines())


def test_health_reports_the_database(anon, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from app import main

    assert anon.get("/api/health").json() == {"status": "ok"}

    class Broken:
        def connect(self):
            raise OperationalError("select", {}, Exception("down"))

    monkeypatch.setattr(main, "engine", Broken())
    assert anon.get("/api/health").status_code == 503
