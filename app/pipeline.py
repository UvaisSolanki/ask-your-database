"""Question -> SQL -> check -> run, reporting each step as it happens."""

from collections.abc import AsyncIterator
from typing import Any

import asyncpg

from app.ai import Complete, first_messages, retry_messages
from app.checker import UnsafeSql, check_sql
from app.database import QueryFailed, Table, run_query

Step = tuple[str, Any]


async def answer(
    question: str,
    schema: dict[str, Table],
    pool: asyncpg.Pool,
    complete: Complete,
    examples: bool = True,
    retry: bool = True,
) -> AsyncIterator[Step]:
    """Yields ("sql", CheckedSql), ("retry", reason), then one last step:
    ("result", (Result, message)), ("clarify", message), ("refuse", message) or ("failed", reason).
    """
    messages = first_messages(question, schema, examples)
    for attempt in range(2 if retry else 1):
        draft = await complete(messages)
        if draft.action != "answer":
            yield draft.action, draft.message
            return
        try:
            checked = check_sql(draft.sql, set(schema))
            yield "sql", checked
            result = await run_query(pool, checked.sql)
        except (UnsafeSql, QueryFailed) as e:
            if attempt == 0 and retry:
                yield "retry", str(e)
                messages = retry_messages(messages, draft, str(e))
                continue
            yield "failed", str(e)
            return
        yield "result", (result, draft.message)
        return
