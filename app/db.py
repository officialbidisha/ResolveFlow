"""App-level Postgres state: GitHub OAuth sessions, per-thread ownership,
and the daily per-user analyze cap. Separate from `graph/build.py`'s
`AsyncPostgresSaver`, which owns its own tables (LangGraph's checkpoint
schema) against the same DATABASE_URL — this module never touches those.

A session row holds the visitor's real GitHub access token server-side;
the browser only ever holds an opaque, random session_id in an httpOnly
cookie. That's what keeps a stolen/leaked cookie from being directly
usable outside this app's own session lookup, and keeps the token out of
anything client-visible (network tab, JS, logs of the frontend).

The token is encrypted at rest (app/token_crypto.py). A row this process
cannot decrypt is never used: the visitor is asked to sign in again.
Plaintext rows from before encryption are deleted, not migrated, at
startup, on every new sign-in and when their session cookie is presented.
(The repeats matter: during a rolling deploy, an instance still running the
old code can write plaintext after a new instance's startup cleanup.)
"""

from __future__ import annotations

import logging
import secrets
from datetime import date

from cryptography.fernet import MultiFernet
from psycopg_pool import AsyncConnectionPool

from app import token_crypto

log = logging.getLogger("resolveflow.db")

DAILY_ANALYZE_LIMIT = 30

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id      TEXT PRIMARY KEY,
    github_user_id  BIGINT NOT NULL,
    github_login    TEXT NOT NULL,
    github_token    TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per GitHub account that has ever signed in. Logging out deletes the
-- session row, so this is the only lasting record of who used the app. It
-- never holds a token.
CREATE TABLE IF NOT EXISTS users (
    github_user_id   BIGINT PRIMARY KEY,
    github_login     TEXT NOT NULL,
    first_sign_in_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_sign_in_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS thread_owners (
    thread_id       TEXT PRIMARY KEY,
    github_user_id  BIGINT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Server-side CSRF state for the OAuth handshake. Not a cookie: Vercel
-- gives this deployment more than one live domain alias (its short
-- <project>.vercel.app auto-alias alongside the canonical
-- <project>-<team>.vercel.app one this app's single GitHub OAuth callback
-- URL is registered against), and a visitor can start the login on either
-- one. A host-only cookie set on the *starting* domain never reaches the
-- callback when it lands on the *other* domain, so state must be looked
-- up here instead of read back from the browser.
CREATE TABLE IF NOT EXISTS oauth_states (
    state           TEXT PRIMARY KEY,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analyze_calls (
    github_user_id  BIGINT NOT NULL,
    day             DATE NOT NULL,
    count           INT NOT NULL DEFAULT 0,
    PRIMARY KEY (github_user_id, day)
);

CREATE TABLE IF NOT EXISTS feedback (
    id              SERIAL PRIMARY KEY,
    thread_id       TEXT NOT NULL,
    github_user_id  BIGINT NOT NULL,
    repo            TEXT NOT NULL,
    issue_number    INT NOT NULL,
    verdict         TEXT NOT NULL CHECK (verdict IN ('correct', 'incorrect', 'incomplete')),
    reason          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_feedback_thread_id ON feedback(thread_id);
CREATE INDEX IF NOT EXISTS idx_feedback_repo_issue ON feedback(repo, issue_number);
"""


# Only plaintext matches. Rows encrypted with a key this process does not have
# are left alone: during a key rotation another instance can still read them.
_DELETE_PLAINTEXT_SESSIONS = "DELETE FROM sessions WHERE NOT starts_with(github_token, %s)"


# Seeds users from sessions that predate the table. Must run before the
# plaintext cleanup, which deletes those sessions.
_BACKFILL_USERS = """
INSERT INTO users (github_user_id, github_login, first_sign_in_at, last_sign_in_at)
SELECT github_user_id, (array_agg(github_login ORDER BY created_at DESC))[1], min(created_at), max(created_at)
FROM sessions
GROUP BY github_user_id
ON CONFLICT (github_user_id) DO NOTHING
"""


class SessionUnreadable(Exception):
    """The session exists but its stored token cannot be decrypted."""


class SessionUser:
    def __init__(self, github_user_id: int, github_login: str, github_token: str):
        self.github_user_id = github_user_id
        self.github_login = github_login
        self.github_token = github_token


async def setup(pool: AsyncConnectionPool) -> None:
    async with pool.connection() as conn:
        await conn.execute(_SCHEMA)
        await conn.execute(_BACKFILL_USERS)
        cur = await conn.execute(_DELETE_PLAINTEXT_SESSIONS, (token_crypto.ENCRYPTED_PREFIX,))
        if cur.rowcount:
            log.warning("deleted %d session(s) holding an unencrypted token", cur.rowcount)


async def create_session(
    pool: AsyncConnectionPool, cipher: MultiFernet, github_user_id: int, github_login: str, github_token: str
) -> str:
    session_id = secrets.token_urlsafe(32)
    encrypted = token_crypto.encrypt_token(cipher, github_token)
    async with pool.connection() as conn:
        await conn.execute(_DELETE_PLAINTEXT_SESSIONS, (token_crypto.ENCRYPTED_PREFIX,))
        await conn.execute(
            "INSERT INTO sessions (session_id, github_user_id, github_login, github_token) "
            "VALUES (%s, %s, %s, %s)",
            (session_id, github_user_id, github_login, encrypted),
        )
        # The login is refreshed because GitHub accounts can be renamed.
        await conn.execute(
            "INSERT INTO users (github_user_id, github_login) VALUES (%s, %s) "
            "ON CONFLICT (github_user_id) DO UPDATE SET "
            "github_login = EXCLUDED.github_login, last_sign_in_at = now()",
            (github_user_id, github_login),
        )
    return session_id


async def get_session_user(
    pool: AsyncConnectionPool, cipher: MultiFernet, session_id: str
) -> SessionUser | None:
    """None if there is no such session. Raises SessionUnreadable if there is
    one but its token cannot be decrypted."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT github_user_id, github_login, github_token FROM sessions WHERE session_id = %s",
            (session_id,),
        )
        row = await cur.fetchone()
    if row is None:
        return None
    github_user_id, github_login, stored = row
    token = token_crypto.decrypt_token(cipher, stored)
    if token is None:
        if not stored.startswith(token_crypto.ENCRYPTED_PREFIX):
            await delete_session(pool, session_id)
        log.warning("unreadable session token for github_user_id=%s", github_user_id)
        raise SessionUnreadable
    return SessionUser(github_user_id, github_login, token)


async def delete_session(pool: AsyncConnectionPool, session_id: str) -> None:
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))


async def insert_oauth_state(pool: AsyncConnectionPool, state: str) -> None:
    async with pool.connection() as conn:
        await conn.execute("INSERT INTO oauth_states (state) VALUES (%s)", (state,))


async def consume_oauth_state(pool: AsyncConnectionPool, state: str) -> bool:
    """Single-use, 10-minute-TTL check: true iff `state` was issued and not yet consumed/expired."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM oauth_states WHERE state = %s AND created_at > now() - interval '10 minutes' "
            "RETURNING state",
            (state,),
        )
        row = await cur.fetchone()
    return row is not None


async def record_thread_owner(pool: AsyncConnectionPool, thread_id: str, github_user_id: int) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO thread_owners (thread_id, github_user_id) VALUES (%s, %s)",
            (thread_id, github_user_id),
        )


async def get_thread_owner(pool: AsyncConnectionPool, thread_id: str) -> int | None:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT github_user_id FROM thread_owners WHERE thread_id = %s", (thread_id,)
        )
        row = await cur.fetchone()
    return row[0] if row else None


async def increment_and_check_daily_limit(pool: AsyncConnectionPool, github_user_id: int) -> bool:
    """Atomically increments today's analyze count for this user and
    returns whether they're still within DAILY_ANALYZE_LIMIT (True = ok).
    """
    async with pool.connection() as conn:
        cur = await conn.execute(
            "INSERT INTO analyze_calls (github_user_id, day, count) VALUES (%s, %s, 1) "
            "ON CONFLICT (github_user_id, day) DO UPDATE SET count = analyze_calls.count + 1 "
            "RETURNING count",
            (github_user_id, date.today()),
        )
        (count,) = await cur.fetchone()
    return count <= DAILY_ANALYZE_LIMIT


async def submit_feedback(
    pool: AsyncConnectionPool,
    thread_id: str,
    github_user_id: int,
    repo: str,
    issue_number: int,
    verdict: str,
    reason: str | None = None,
) -> None:
    """Store customer feedback on a diagnosis."""
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO feedback (thread_id, github_user_id, repo, issue_number, verdict, reason) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (thread_id, github_user_id, repo, issue_number, verdict, reason),
        )


async def get_feedback_by_issue(pool: AsyncConnectionPool, repo: str, issue_number: int) -> list[dict]:
    """Get all feedback for a specific issue."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT id, thread_id, github_user_id, verdict, reason, created_at "
            "FROM feedback WHERE repo = %s AND issue_number = %s "
            "ORDER BY created_at DESC",
            (repo, issue_number),
        )
        rows = await cur.fetchall()
    return [
        {
            "id": row[0],
            "thread_id": row[1],
            "github_user_id": row[2],
            "verdict": row[3],
            "reason": row[4],
            "created_at": row[5],
        }
        for row in rows
    ]


async def get_feedback_summary(pool: AsyncConnectionPool) -> dict:
    """Get aggregated feedback stats for monitoring."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT verdict, COUNT(*) as count FROM feedback GROUP BY verdict"
        )
        rows = await cur.fetchall()
    return {row[0]: row[1] for row in rows}
