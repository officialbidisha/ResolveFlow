"""Keep-awake self-ping: no network (httpx.MockTransport) and no real waiting
(the module's sleep is replaced and records the delays it was asked for).

Run with: uv run pytest tests/test_keep_awake.py
"""

from __future__ import annotations

import asyncio
import types

import httpx
import pytest

from app import keep_awake

BASE = "https://example.onrender.com"


@pytest.fixture
def harness(monkeypatch):
    """Runs keep_awake.running() against scripted responses, one per ping.
    An Exception in the script is raised by the transport. Once the script is
    used up the loop parks in sleep, as it would between real pings."""
    monkeypatch.setenv("RENDER_EXTERNAL_URL", BASE)
    monkeypatch.delenv("KEEP_AWAKE", raising=False)

    def run(script):
        urls: list[str] = []
        delays: list[float] = []
        tasks: list[asyncio.Task] = []

        async def main():
            parked = asyncio.Event()

            async def fake_sleep(delay):
                delays.append(delay)
                if len(urls) == len(script):
                    parked.set()
                    await asyncio.Event().wait()

            def respond(request):
                urls.append(str(request.url))
                outcome = script[len(urls) - 1]
                if isinstance(outcome, Exception):
                    raise outcome
                return httpx.Response(outcome)

            def create_task(coro):
                tasks.append(asyncio.create_task(coro))
                return tasks[-1]

            real_client = httpx.AsyncClient
            monkeypatch.setattr(
                keep_awake,
                "httpx",
                types.SimpleNamespace(
                    AsyncClient=lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw)
                ),
            )
            monkeypatch.setattr(
                keep_awake,
                "asyncio",
                types.SimpleNamespace(sleep=fake_sleep, create_task=create_task, gather=asyncio.gather),
            )
            async with keep_awake.running():
                if tasks:
                    await asyncio.wait_for(parked.wait(), timeout=5)
                    assert not tasks[0].done()

        asyncio.run(main())
        return urls, delays, tasks

    return run


def test_pings_public_health_url_on_the_interval(harness):
    urls, delays, _ = harness([200, 200])
    assert urls == [f"{BASE}/api/health"] * 2
    assert delays == [keep_awake.PING_INTERVAL_SECONDS] * 3


def test_failures_are_logged_and_retried_sooner(harness, monkeypatch):
    # Not caplog: install_logging() stops this logger propagating to it.
    warnings: list[tuple] = []
    monkeypatch.setattr(keep_awake.log, "warning", lambda *args: warnings.append(args))
    urls, delays, _ = harness([httpx.ConnectError("down"), 503, 200])
    assert len(urls) == 3
    interval, retry = keep_awake.PING_INTERVAL_SECONDS, keep_awake.RETRY_SECONDS
    assert delays == [interval, retry, retry, interval]
    assert len(warnings) == 2


def test_one_failed_ping_still_fits_inside_the_idle_limit():
    worst = keep_awake.PING_INTERVAL_SECONDS + keep_awake.PING_TIMEOUT_SECONDS + keep_awake.RETRY_SECONDS
    assert worst < 15 * 60


def test_task_is_cancelled_on_shutdown(harness):
    _, _, tasks = harness([200])
    assert len(tasks) == 1
    assert tasks[0].cancelled()


def test_does_nothing_without_render_url(harness, monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL")
    assert harness([]) == ([], [], [])


@pytest.mark.parametrize("value", ["false", "0", "no", "OFF"])
def test_can_be_turned_off_on_render(harness, monkeypatch, value):
    monkeypatch.setenv("KEEP_AWAKE", value)
    assert harness([]) == ([], [], [])


def test_ping_url_handles_trailing_slash_and_empty_value():
    assert keep_awake.ping_url({"RENDER_EXTERNAL_URL": f"{BASE}/"}) == f"{BASE}/api/health"
    # Render sets the variable to an empty string on non-web service types.
    assert keep_awake.ping_url({"RENDER_EXTERNAL_URL": ""}) is None
