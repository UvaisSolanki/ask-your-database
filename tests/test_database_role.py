"""Proves what the read-only role can't do, with no help from the SQL checker."""

import asyncpg
import pytest

from tests.helpers import READER_URL

TABLES = [
    "album", "artist", "customer", "employee", "genre", "invoice", "invoice_line",
    "media_type", "playlist", "playlist_track", "track",
]  # fmt: skip


@pytest.fixture
async def writable():
    """The worst case: the attacker has already turned off the read-only default."""
    conn = await asyncpg.connect(READER_URL)
    await conn.execute("SET default_transaction_read_only = off")
    yield conn
    await conn.close()


async def test_can_read_every_demo_table(writable):
    for table in TABLES:
        assert await writable.fetchval(f"SELECT count(*) FROM {table}") > 0


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("sql", ["DELETE FROM {}", "TRUNCATE {}", "DROP TABLE {}"])
async def test_cannot_change_tables(writable, table, sql):
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await writable.execute(sql.format(table))


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO genre VALUES (99, 'x')",
        "UPDATE track SET unit_price = 0",
        "CREATE TABLE mine (id int)",
        "CREATE TEMP TABLE mine (id int)",
        "CREATE SCHEMA mine",
        "CREATE ROLE friend",
        "SELECT lo_create(0)",
        "SELECT lo_from_bytea(0, 'x')",
        "COPY genre TO PROGRAM 'id'",
        "COPY genre TO '/tmp/x'",
        "SET ROLE postgres",
        "SET temp_file_limit = -1",
    ],
)
async def test_cannot_write_or_gain_rights(writable, sql):
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await writable.execute(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT email FROM customer",
        "SELECT * FROM customer",
        "SELECT c FROM customer c",
        "SELECT birth_date FROM employee",
        "SELECT billing_address FROM invoice",
        "SELECT rolpassword FROM pg_authid",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT pg_ls_dir('/')",
    ],
)
async def test_cannot_read_anything_else(writable, sql):
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await writable.fetch(sql)


@pytest.mark.parametrize("database", ["postgres", "template1"])
async def test_cannot_open_other_databases(database):
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await asyncpg.connect(READER_URL.replace("/chinook", f"/{database}"))


async def test_read_only_and_timeout_are_on_by_default():
    conn = await asyncpg.connect(READER_URL)
    try:
        assert await conn.fetchval("SHOW default_transaction_read_only") == "on"
        with pytest.raises(asyncpg.QueryCanceledError):
            await conn.fetch("SELECT pg_sleep(10)")
    finally:
        await conn.close()
