"""Pings this service's own public URL so Render's free tier does not stop it.

Render spins a free web service down after 15 minutes without inbound
traffic. The request has to leave the process and come back through Render's
proxy to count, which is why this uses the public URL and not localhost.

What it cannot do: wake an instance that is already asleep (nothing is
running to send the ping), or outlast the workspace's free instance hours.
See "Render Free Tier" in docs/DEPLOYMENT.md.

Only runs where Render sets RENDER_EXTERNAL_URL, so it is off locally, in
tests and on EKS. KEEP_AWAKE=false turns it off on Render too.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator, Mapping

import httpx

PING_INTERVAL_SECONDS = 10 * 60
# After a failure, waiting a full interval would leave a 20 minute gap, longer
# than the 15 minute idle limit. Retry soon enough to stay inside it.
RETRY_SECONDS = 2 * 60
PING_TIMEOUT_SECONDS = 30

log = logging.getLogger("resolveflow.keep_awake")


def ping_url(env: Mapping[str, str] = os.environ) -> str | None:
    """The URL to ping, or None when keep-awake should not run."""
    base = env.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    if not base or env.get("KEEP_AWAKE", "").strip().lower() in ("false", "0", "no", "off"):
        return None
    # /api/health does no database work, so pings never touch Postgres.
    return f"{base}/api/health"


async def _ping_forever(url: str, client: httpx.AsyncClient) -> None:
    delay = PING_INTERVAL_SECONDS
    while True:
        await asyncio.sleep(delay)
        try:
            (await client.get(url)).raise_for_status()
            delay = PING_INTERVAL_SECONDS
        except Exception as exc:  # noqa: BLE001 -- one failed ping must not end the loop
            log.warning("keep-awake ping failed: %r", exc)
            delay = RETRY_SECONDS


@asynccontextmanager
async def running() -> AsyncIterator[None]:
    """Pings in the background for the duration of the block, if enabled."""
    url = ping_url()
    if url is None:
        yield
        return
    async with httpx.AsyncClient(timeout=PING_TIMEOUT_SECONDS) as client:
        task = asyncio.create_task(_ping_forever(url, client))
        log.info("keep-awake on: pinging %s every %ss", url, PING_INTERVAL_SECONDS)
        try:
            yield
        finally:
            task.cancel()
            # return_exceptions: the task's own CancelledError is expected.
            await asyncio.gather(task, return_exceptions=True)
