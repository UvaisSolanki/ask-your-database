"""Decides whether a query's result answers the question, whatever its SQL looks like."""

from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import permutations
from typing import Any

Rows = list[tuple[Any, ...]]


def plain(value: Any) -> Any:
    """Make equal answers compare equal: 5, 5.0 and Decimal('5.001') are all the same amount."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float | Decimal):
        return round(float(value), 2) + 0.0
    if isinstance(value, timedelta):
        # Postgres gives "13 days" or 13 depending on how the query subtracts two dates.
        return round(value.total_seconds() / 86400, 2)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return f"{value.isoformat()}T00:00:00"
    return value


def same_result(expected: Rows, actual: Rows, ordered: bool = False) -> bool:
    """True if the actual rows contain the expected answer.

    - Column names and column order don't matter.
    - Extra columns are fine: showing the count beside the name isn't a wrong answer.
    - Every row must match, with nothing extra and nothing missing, duplicates included.
    - Row order matters only when the question asks for an order.
    """
    if len(expected) != len(actual):
        return False
    if not expected:
        return True
    want = [tuple(plain(v) for v in row) for row in expected]
    got = [tuple(plain(v) for v in row) for row in actual]

    # For each expected column, the actual columns holding the same values. Cheap, and leaves few
    # combinations to try below.
    want_columns = [Counter(c) for c in zip(*want, strict=True)]
    got_columns = [Counter(c) for c in zip(*got, strict=True)]
    useful = [i for i, c in enumerate(got_columns) if c in want_columns]
    for picked in permutations(useful, len(want_columns)):
        if any(got_columns[i] != w for i, w in zip(picked, want_columns, strict=True)):
            continue
        rows = [tuple(row[i] for i in picked) for row in got]
        if rows == want if ordered else Counter(rows) == Counter(want):
            return True
    return False
