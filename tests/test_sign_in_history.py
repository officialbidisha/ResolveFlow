"""The users table: a record of who signed in that outlives the session.

Needs TEST_DATABASE_URL to point at a throwaway Postgres (CI provides one);
these tests delete rows from its sessions and users tables.
"""

from __future__ import annotations

import asyncio
import os

import pytest
from cryptography.fernet import Fernet
from psycopg_pool import AsyncConnectionPool

from app import db, token_crypto

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set")

TOKEN = "gho_test_sign_in_history"


def run(scenario) -> None:
    async def main():
        async with AsyncConnectionPool(DATABASE_URL, min_size=1, max_size=2, open=False) as pool:
            await db.setup(pool)
            await query(pool, "DELETE FROM sessions")
            await query(pool, "DELETE FROM users")
            await scenario(pool, token_crypto.load_cipher(Fernet.generate_key().decode()))

    asyncio.run(main())


async def query(pool, sql: str, params=()) -> list[tuple]:
    async with pool.connection() as conn:
        cur = await conn.execute(sql, params)
        return await cur.fetchall() if cur.description else []


async def users(pool) -> list[tuple]:
    return await query(
        pool, "SELECT github_user_id, github_login, first_sign_in_at, last_sign_in_at FROM users ORDER BY 1"
    )


def test_record_survives_logout():
    async def scenario(pool, cipher):
        session_id = await db.create_session(pool, cipher, 7, "octocat", TOKEN)
        await db.delete_session(pool, session_id)
        assert await query(pool, "SELECT 1 FROM sessions") == []
        assert [row[:2] for row in await users(pool)] == [(7, "octocat")]

    run(scenario)


def test_repeat_sign_in_updates_name_and_last_time_only():
    async def scenario(pool, cipher):
        await db.create_session(pool, cipher, 7, "octocat", TOKEN)
        ((_, _, first, _),) = await users(pool)
        await db.create_session(pool, cipher, 7, "octocat-renamed", TOKEN)
        ((_, login, first_again, last),) = await users(pool)
        assert login == "octocat-renamed"
        assert first_again == first < last

    run(scenario)


def test_startup_records_plaintext_sessions_before_deleting_them():
    async def scenario(pool, cipher):
        for session_id, login, day in (("a", "old-name", "2026-08-01"), ("b", "new-name", "2026-08-22")):
            await query(
                pool,
                "INSERT INTO sessions (session_id, github_user_id, github_login, github_token, created_at) "
                "VALUES (%s, 9, %s, %s, %s)",
                (session_id, login, TOKEN, day),
            )
        await db.setup(pool)
        await db.setup(pool)  # a restart must not change anything
        assert await query(pool, "SELECT 1 FROM sessions") == []
        ((user_id, login, first, last),) = await users(pool)
        assert (user_id, login) == (9, "new-name")
        assert first < last

    run(scenario)
