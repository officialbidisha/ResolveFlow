"""One log line per page load: where a visit came from and what opened it.

The frontend calls /api/auth/me on load and sends the link's `?ref=` tag and
the referring site's hostname as headers. Every value here is chosen by the
caller, so it is a hint for reading logs, never an input to any decision.
"""

from __future__ import annotations

import json
import logging
import re

from fastapi import Request

log = logging.getLogger("resolveflow.visits")

_TAG = re.compile(r"[A-Za-z0-9_-]{1,40}")
_HOST = re.compile(r"[A-Za-z0-9.-]{1,253}")
_MAX_USER_AGENT = 300


def _matching(pattern: re.Pattern[str], value: str | None) -> str:
    return value if value and pattern.fullmatch(value) else "-"


async def log_visit(request: Request) -> None:
    headers = request.headers
    log.info(
        "visit ip=%s session_cookie=%s ref=%s referrer=%s ua=%s",
        request.client.host if request.client else "-",
        "yes" if "session_id" in request.cookies else "no",
        _matching(_TAG, headers.get("x-visit-ref")),
        _matching(_HOST, headers.get("x-visit-referrer")),
        # Quoted and escaped, so it cannot forge other fields or a new line.
        json.dumps(headers.get("user-agent", "")[:_MAX_USER_AGENT]),
    )
