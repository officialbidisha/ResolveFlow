"""Encryption at rest for the GitHub token in the sessions table.

The cipher and startup tests need nothing external. The database tests run
only when TEST_DATABASE_URL points at a throwaway Postgres (CI provides one);
they delete rows from its sessions table. Every key here is generated per run.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet, MultiFernet

from app import db, token_crypto

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "gho_test_session_token_8c21"
DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

needs_postgres = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set")


def new_key() -> str:
    return Fernet.generate_key().decode()


def cipher(*keys: str) -> MultiFernet:
    return token_crypto.load_cipher(",".join(keys or (new_key(),)))


def tamper(stored: str) -> str:
    i = len(stored) // 2
    return stored[:i] + ("A" if stored[i] != "A" else "B") + stored[i + 1 :]


# --- cipher -----------------------------------------------------------------


def test_round_trip_and_ciphertext_hides_the_token():
    c = cipher()
    stored = token_crypto.encrypt_token(c, TOKEN)
    assert stored.startswith("fernet:")
    assert TOKEN not in stored
    assert token_crypto.decrypt_token(c, stored) == TOKEN


def test_wrong_key_tampering_and_plaintext_give_nothing():
    c = cipher()
    stored = token_crypto.encrypt_token(c, TOKEN)
    assert token_crypto.decrypt_token(cipher(), stored) is None
    assert token_crypto.decrypt_token(c, tamper(stored)) is None
    for junk in (TOKEN, "", "fernet:", "fernet:not-a-token", "fernet:é"):
        assert token_crypto.decrypt_token(c, junk) is None


def test_rotation_new_key_encrypts_and_old_key_still_decrypts():
    old, new = new_key(), new_key()
    before = token_crypto.encrypt_token(cipher(old), TOKEN)
    rotated = cipher(new, old)

    assert token_crypto.decrypt_token(rotated, before) == TOKEN
    after = token_crypto.encrypt_token(rotated, TOKEN)
    assert token_crypto.decrypt_token(cipher(new), after) == TOKEN
    assert token_crypto.decrypt_token(cipher(old), after) is None


@pytest.mark.parametrize("raw", [None, "", "   ", ",", "short", f"{new_key()},", f"{new_key()},not-a-key"])
def test_missing_or_malformed_keys_are_rejected(raw):
    with pytest.raises(RuntimeError, match="TOKEN_ENCRYPTION_KEYS") as excinfo:
        token_crypto.load_cipher(raw)
    message = str(excinfo.value)
    assert all(key.strip() not in message for key in (raw or "").split(",") if len(key) > 20)


def _import_api(keys: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "DATABASE_URL": "postgresql://unused:unused@127.0.0.1:1/unused",
        "FRONTEND_URL": "http://localhost:5173",
        "GITHUB_OAUTH_CLIENT_ID": "test-client",
        "GITHUB_OAUTH_CLIENT_SECRET": "test-secret",
        # Always set, even when empty, so a developer's .env cannot fill it in.
        "TOKEN_ENCRYPTION_KEYS": keys,
    }
    return subprocess.run(
        [sys.executable, "-c", "import app.main"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120
    )


@pytest.mark.parametrize("keys", ["", "definitely-not-a-fernet-key-value"])
def test_api_refuses_to_start_without_a_usable_key(keys):
    result = _import_api(keys)
    assert result.returncode != 0
    assert "TOKEN_ENCRYPTION_KEYS" in result.stderr
    if keys:
        assert keys not in result.stderr + result.stdout


def test_api_starts_with_a_valid_key():
    result = _import_api(new_key())
    assert result.returncode == 0, result.stderr


# --- sessions table ---------------------------------------------------------


@pytest.fixture
def api(monkeypatch):
    """app.main with a test environment and a fresh key."""
    for name, value in {
        "DATABASE_URL": DATABASE_URL or "",
        "FRONTEND_URL": "http://localhost:5173",
        "GITHUB_OAUTH_CLIENT_ID": "test-client",
        "GITHUB_OAUTH_CLIENT_SECRET": "test-secret",
        "TOKEN_ENCRYPTION_KEYS": new_key(),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delitem(sys.modules, "app.main", raising=False)
    import app.main as main

    return main


def run_with_pool(scenario):
    async def main():
        from psycopg_pool import AsyncConnectionPool

        async with AsyncConnectionPool(DATABASE_URL, min_size=1, max_size=2, open=False) as pool:
            await pool.open()
            await db.setup(pool)
            async with pool.connection() as conn:
                await conn.execute("DELETE FROM sessions")
            await scenario(pool)

    asyncio.run(main())


async def stored_tokens(pool) -> dict[str, str]:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT session_id, github_token FROM sessions")
        return dict(await cur.fetchall())


async def write_raw(pool, session_id: str, value: str) -> None:
    """A row as the pre-encryption code, or an attacker, would leave it."""
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO sessions (session_id, github_user_id, github_login, github_token) VALUES (%s, 1, 'x', %s) "
            "ON CONFLICT (session_id) DO UPDATE SET github_token = EXCLUDED.github_token",
            (session_id, value),
        )


async def assert_must_sign_in_again(api, pool, session_id: str) -> None:
    api._state["pool"] = pool
    request = SimpleNamespace(cookies={api.SESSION_COOKIE: session_id})
    with pytest.raises(api.HTTPException) as excinfo:
        await api.current_user(request)
    assert excinfo.value.status_code == 401
    assert "sign in again" in excinfo.value.detail


@needs_postgres
def test_database_holds_ciphertext_and_lookup_round_trips():
    async def scenario(pool):
        c = cipher()
        session_id = await db.create_session(pool, c, 7, "octocat", TOKEN)
        stored = (await stored_tokens(pool))[session_id]
        assert stored.startswith("fernet:") and TOKEN not in stored
        user = await db.get_session_user(pool, c, session_id)
        assert (user.github_user_id, user.github_login, user.github_token) == (7, "octocat", TOKEN)
        assert await db.get_session_user(pool, c, "no-such-session") is None

    run_with_pool(scenario)


@needs_postgres
def test_oauth_callback_stores_ciphertext(api, monkeypatch):
    def github(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(200, json={"access_token": TOKEN})
        return httpx.Response(200, json={"id": 7, "login": "octocat"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(api.httpx, "AsyncClient", lambda: real_client(transport=httpx.MockTransport(github)))

    async def scenario(pool):
        api._state["pool"] = pool
        await db.insert_oauth_state(pool, "state-for-callback-test")
        await api.github_callback(None, code="code", state="state-for-callback-test")

        ((session_id, stored),) = (await stored_tokens(pool)).items()
        assert stored.startswith("fernet:") and TOKEN not in stored
        user = await api.current_user(SimpleNamespace(cookies={api.SESSION_COOKIE: session_id}))
        assert user.github_token == TOKEN

    run_with_pool(scenario)


@needs_postgres
def test_unknown_key_and_tampering_require_sign_in_without_deleting_the_row(api, caplog):
    async def scenario(pool):
        other = await db.create_session(pool, cipher(), 7, "octocat", TOKEN)
        await assert_must_sign_in_again(api, pool, other)

        mine = await db.create_session(pool, api.TOKEN_CIPHER, 7, "octocat", TOKEN)
        await write_raw(pool, mine, tamper((await stored_tokens(pool))[mine]))
        await assert_must_sign_in_again(api, pool, mine)

        # Another instance may hold the right key, so ciphertext is kept.
        assert set(await stored_tokens(pool)) == {other, mine}

    with caplog.at_level(logging.WARNING):
        run_with_pool(scenario)
    assert TOKEN not in caplog.text


@needs_postgres
def test_plaintext_row_is_never_used_and_is_deleted_on_lookup(api, caplog):
    async def scenario(pool):
        await write_raw(pool, "legacy", TOKEN)
        await assert_must_sign_in_again(api, pool, "legacy")
        assert await stored_tokens(pool) == {}

    with caplog.at_level(logging.WARNING):
        run_with_pool(scenario)
    assert TOKEN not in caplog.text


@needs_postgres
def test_plaintext_rows_are_purged_at_startup_and_on_sign_in():
    async def scenario(pool):
        c = cipher()
        kept = await db.create_session(pool, c, 7, "octocat", TOKEN)

        await write_raw(pool, "legacy", TOKEN)
        await db.setup(pool)
        assert set(await stored_tokens(pool)) == {kept}

        # Written by an old instance after the new one had already started.
        await write_raw(pool, "late", TOKEN)
        newer = await db.create_session(pool, c, 8, "hubot", TOKEN)
        assert set(await stored_tokens(pool)) == {kept, newer}

    run_with_pool(scenario)
