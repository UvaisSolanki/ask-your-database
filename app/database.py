from dataclasses import dataclass
from typing import Any

import asyncpg

MAX_ROWS = 200
# A single row can hold megabytes of glued-together text, so limiting rows is not enough.
MAX_RESULT_CHARS = 200_000
STATEMENT_TIMEOUT_MS = 3000


@dataclass(frozen=True)
class Result:
    columns: list[str]
    rows: list[tuple[Any, ...]]
    truncated: bool


@dataclass(frozen=True)
class Table:
    name: str
    columns: list[tuple[str, str]]
    # (column, other table, other column)
    links: list[tuple[str, str, str]]

    def describe(self) -> str:
        columns = ", ".join(f"{name} {kind}" for name, kind in self.columns)
        links = "".join(f"\n  {c} -> {table}.{other}" for c, table, other in self.links)
        return f"{self.name}({columns}){links}"


class QueryFailed(Exception):
    """Postgres refused or stopped the query. The message describes the query, not the server."""


async def connect(url: str) -> asyncpg.Pool:
    return await asyncpg.create_pool(url, min_size=1, max_size=5, command_timeout=10)


async def run_query(pool: asyncpg.Pool, sql: str) -> Result:
    """Run SQL that check_sql has accepted."""
    async with pool.acquire(timeout=5) as conn:
        try:
            async with conn.transaction(readonly=True):
                await conn.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
                query = await conn.prepare(sql)
                # Reading through a cursor limits the rows without editing the query.
                rows = await (await query.cursor()).fetch(MAX_ROWS + 1)
        except asyncpg.QueryCanceledError:
            raise QueryFailed("The query took too long and was stopped.") from None
        except asyncpg.OutOfMemoryError:
            raise QueryFailed("The query needed too much memory and was stopped.") from None
        except asyncpg.PostgresConnectionError:
            raise
        except asyncpg.InsufficientPrivilegeError as e:
            raise QueryFailed(
                f"{e}. Contact details and birth dates are hidden, so name columns instead of *."
            ) from None
        except asyncpg.PostgresError as e:
            hint = f" {e.hint}" if getattr(e, "hint", None) else ""
            raise QueryFailed(f"{e}.{hint}") from None
        columns = [a.name for a in query.get_attributes()]
    size = 0
    for row in rows:
        size += sum(len(v) if isinstance(v, str) else len(str(v)) for v in row)
        if size > MAX_RESULT_CHARS:
            raise QueryFailed("The result is too large to show.")
    return Result(columns, [tuple(r) for r in rows[:MAX_ROWS]], len(rows) > MAX_ROWS)


async def read_schema(pool: asyncpg.Pool) -> dict[str, Table]:
    """Tables and columns this role may read. Postgres leaves out the ones it may not."""
    columns = await pool.fetch(
        """SELECT table_name::text AS t, column_name::text AS c, data_type::text AS kind
           FROM information_schema.columns WHERE table_schema = 'public'
           ORDER BY table_name, ordinal_position"""
    )
    links = await pool.fetch(
        """SELECT k.conrelid::regclass::text AS t, a.attname::text AS c,
                  k.confrelid::regclass::text AS other_t, b.attname::text AS other_c
           FROM pg_constraint k
           JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = k.conkey[1]
           JOIN pg_attribute b ON b.attrelid = k.confrelid AND b.attnum = k.confkey[1]
           WHERE k.contype = 'f' ORDER BY 1, 2"""
    )
    short = {
        "character varying": "text",
        "timestamp without time zone": "timestamp",
        "integer": "int",
    }
    tables: dict[str, Table] = {}
    for row in columns:
        table = tables.setdefault(row["t"], Table(row["t"], [], []))
        table.columns.append((row["c"], short.get(row["kind"], row["kind"])))
    for row in links:
        tables[row["t"]].links.append((row["c"], row["other_t"], row["other_c"]))
    return tables
