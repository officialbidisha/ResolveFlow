"""A missing issue is the caller's mistake (404), not an upstream failure (502).

No network: requests.get is replaced with canned GitHub responses.
"""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import requests
from cryptography.fernet import Fernet

from app.limits import AnalysisGate
from graph.nodes import fetch_evidence as fe
from tools import github_client

ISSUE_READS = [github_client.get_issue, github_client.get_comments, github_client.get_linked_pull_request]


def respond(status: int, body: bytes = b"{}") -> requests.Response:
    resp = requests.Response()
    resp.status_code = status
    resp._content = body
    return resp


@pytest.mark.parametrize("status", [404, 410])
@pytest.mark.parametrize("read", ISSUE_READS)
def test_every_issue_read_reports_a_missing_issue(monkeypatch, read, status):
    monkeypatch.setattr(requests, "get", lambda *a, **k: respond(status))
    with pytest.raises(github_client.IssueNotFound, match="acme/widgets#7"):
        read("acme/widgets", 7, token="t")


@pytest.mark.parametrize("read", ISSUE_READS)
def test_other_github_errors_are_not_reported_as_missing(monkeypatch, read):
    monkeypatch.setattr(requests, "get", lambda *a, **k: respond(403))
    with pytest.raises(requests.HTTPError) as excinfo:
        read("acme/widgets", 7, token="t")
    assert not isinstance(excinfo.value, github_client.IssueNotFound)


def test_missing_linked_pr_is_not_a_missing_issue(monkeypatch):
    timeline = b'[{"event": "cross-referenced", "source": {"issue": {"number": 9, "pull_request": {}}}}]'
    monkeypatch.setattr(
        requests, "get", lambda url, **k: respond(200, timeline) if url.endswith("/timeline") else respond(404)
    )
    with pytest.raises(requests.HTTPError) as excinfo:
        github_client.get_linked_pull_request("acme/widgets", 7, token="t")
    assert not isinstance(excinfo.value, github_client.IssueNotFound)


@pytest.mark.parametrize("github_status, api_status", [(404, 404), (500, 502)])
def test_analyze_status_code(monkeypatch, github_status, api_status):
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

    monkeypatch.setattr(requests, "get", lambda *a, **k: respond(github_status))
    monkeypatch.setattr(api.db, "increment_and_check_daily_limit", AsyncMock(return_value=True))

    async def run_graph(state, config):
        return await fe.afetch_evidence(state)

    async def main():
        api._state.update(
            pool=None, analysis_gate=AnalysisGate(1, 1), compiled_graph=SimpleNamespace(ainvoke=run_graph)
        )
        user = SimpleNamespace(github_user_id=1, github_token="t")
        await api.analyze(api.AnalyzeRequest(issue_url="https://github.com/acme/widgets/issues/7"), user)

    with pytest.raises(api.HTTPException) as excinfo:
        asyncio.run(main())
    assert excinfo.value.status_code == api_status
    if api_status == 404:
        assert excinfo.value.detail == "Issue acme/widgets#7 was not found, or you don't have access to it"
