"""Each page load leaves one log line, signed in or not, that callers cannot forge."""

from __future__ import annotations

import logging
import sys

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    for name, value in {
        "DATABASE_URL": "",
        "FRONTEND_URL": "http://localhost:5173",
        "GITHUB_OAUTH_CLIENT_ID": "test-client",
        "GITHUB_OAUTH_CLIENT_SECRET": "test-secret",
        "TOKEN_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delitem(sys.modules, "app.main", raising=False)
    import app.main as api

    monkeypatch.setitem(api._state, "pool", None)
    return TestClient(api.app)  # No `with`: lifespan would need Postgres.


@pytest.fixture
def visits(caplog, monkeypatch):
    # install_logging() turns propagation off, which hides records from caplog.
    monkeypatch.setattr(logging.getLogger("resolveflow"), "propagate", True)
    caplog.set_level(logging.INFO, logger="resolveflow.visits")
    return lambda: [r.getMessage() for r in caplog.records if r.name == "resolveflow.visits"]


def test_signed_out_visit_is_logged(client, visits):
    resp = client.get(
        "/api/auth/me",
        headers={"X-Visit-Ref": "resume", "X-Visit-Referrer": "www.linkedin.com", "User-Agent": "Firefox"},
    )
    assert resp.status_code == 401
    assert visits() == [
        'visit ip=testclient session_cookie=no ref=resume referrer=www.linkedin.com ua="Firefox"'
    ]


def test_values_cannot_forge_fields_or_grow_the_line(client, visits):
    client.get(
        "/api/auth/me",
        headers={
            "X-Visit-Ref": "a ip=1.2.3.4",
            "X-Visit-Referrer": "x.com ref=resume",
            "User-Agent": 'x" ref=fake ' + "y" * 5000,
        },
    )
    (line,) = visits()
    assert 'ref=- referrer=- ua="x\\" ref=fake ' in line
    assert len(line) < 450


def test_other_endpoints_do_not_log_visits(client, visits):
    assert client.get("/api/health").status_code == 200
    assert visits() == []
