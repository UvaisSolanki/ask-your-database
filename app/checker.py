"""Second layer of protection: accept one plain SELECT over known tables, refuse everything else.

The database role is the real protection. This gives clearer errors, and stops queries that are
allowed but harmful, such as ones that sleep or eat memory.
"""

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

MAX_SQL_CHARS = 5000

# Only names listed here can be called, so a function nobody thought of is refused.
# Names are sqlglot's own where it knows the function, else the name as written.
ALLOWED_FUNCTIONS = frozenset(
    """
    and or not case if cast exists coalesce nullif greatest least any all array
    count sum avg min max string_agg group_concat array_agg stddev stddev_pop stddev_samp variance variance_pop logical_and logical_or
    percentile_cont percentile_disc mode corr
    row_number rank dense_rank percent_rank cume_dist ntile lag lead first_value last_value nth_value
    abs ceil ceiling floor round trunc mod sqrt power pow sign ln log exp
    lower upper length char_length trim ltrim rtrim btrim substring substr left right concat concat_ws reverse
    replace split_part initcap str_position strpos position starts_with
    extract date_part date_trunc timestamp_trunc to_char time_to_str to_date str_to_date date
    current_date current_timestamp age date_from_parts str_to_time to_number
    """.split()  # noqa: SIM905
)

T = exp.DataType.Type
ALLOWED_TYPES = {
    T.SMALLINT, T.INT, T.BIGINT, T.DECIMAL, T.FLOAT, T.DOUBLE, T.BOOLEAN, T.TEXT, T.VARCHAR,
    T.DATE, T.TIME, T.TIMESTAMP, T.TIMESTAMPTZ, T.INTERVAL,
}  # fmt: skip


class UnsafeSql(Exception):
    """The message is safe to show to the person who asked."""


@dataclass(frozen=True)
class CheckedSql:
    sql: str
    tables: list[str]


def check_sql(sql: str, allowed_tables: set[str]) -> CheckedSql:
    """Return the SQL to run, or raise UnsafeSql.

    The returned SQL is rebuilt from the parsed tree. If this parser and Postgres ever read a
    query differently, Postgres still only sees what was checked.
    """
    if len(sql) > MAX_SQL_CHARS:
        raise UnsafeSql(f"The query is longer than {MAX_SQL_CHARS} characters.")
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except (sqlglot.errors.SqlglotError, RecursionError):
        raise UnsafeSql("This isn't SQL that can be read.") from None
    if len(statements) != 1:
        raise UnsafeSql("Only one statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeSql("Only SELECT is allowed.")

    cte_names = set()
    for cte in tree.find_all(exp.CTE):
        if not isinstance(cte.this, exp.Query):
            raise UnsafeSql("Only SELECT is allowed, also inside WITH.")
        cte_names.add(cte.alias.lower())
    if any(w.args.get("recursive") for w in tree.find_all(exp.With)):
        raise UnsafeSql("WITH RECURSIVE is not allowed.")
    if tree.find(exp.DML, exp.DDL, exp.Command, exp.Into, exp.Lock):
        # Select counts as neither DML nor DDL here.
        raise UnsafeSql("Only reading is allowed: no INTO, FOR UPDATE or changes.")
    if tree.find(exp.Placeholder, exp.Parameter):
        raise UnsafeSql("Placeholders are not allowed.")

    for function in tree.find_all(exp.Func):
        known = not isinstance(function, exp.Anonymous)
        name = (function.sql_name() if known else function.name).lower()
        if name not in ALLOWED_FUNCTIONS:
            raise UnsafeSql(f"The function {name} is not allowed.")
    for cast in tree.find_all(exp.Cast):
        if cast.to.this not in ALLOWED_TYPES:
            raise UnsafeSql(f"Converting to {cast.to.sql('postgres').lower()} is not allowed.")

    tables = []
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if table.catalog or table.db.lower() not in ("", "public") or name.startswith("pg_"):
            # pg_ is refused even as a WITH name: in "WITH pg_x AS (SELECT * FROM pg_x)" the inner
            # one is the real system table.
            raise UnsafeSql("System tables are not allowed.")
        if name in allowed_tables:
            if name not in tables:
                tables.append(name)
        elif name not in cte_names or table.db:
            raise UnsafeSql(f"There is no table called {name or 'that'}.")

    return CheckedSql(tree.sql("postgres", pretty=True, comments=False), tables)
