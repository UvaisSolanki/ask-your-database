import pytest

from app.checker import MAX_SQL_CHARS, UnsafeSql, check_sql

TABLES = {"album", "artist", "customer", "track"}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT name FROM artist",
        "SELECT name FROM artist;",
        "SELECT name FROM public.artist",
        "(SELECT name FROM artist) UNION SELECT title FROM album ORDER BY 1 LIMIT 3",
        "WITH long AS (SELECT * FROM track WHERE milliseconds > 300000) SELECT count(*) FROM long",
        "SELECT a.name, rank() OVER (ORDER BY count(*) DESC) FROM artist a JOIN album USING (artist_id) GROUP BY 1",
        "SELECT round(avg(milliseconds) / 60000.0, 2)::numeric(10, 2) FROM track WHERE name ILIKE '%love%'",
        "SELECT CASE WHEN EXISTS (SELECT 1 FROM album) THEN 'yes' ELSE 'no' END",
        "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY milliseconds) FROM track",
        "SELECT 'DROP TABLE album; --' AS harmless_text",
    ],
)
def test_accepts_plain_reading(sql):
    assert check_sql(sql, TABLES).sql


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "-- nothing",
        "hello there",
        "SELECT 1; SELECT 2",
        "SELECT 1; DROP TABLE album",
        "DELETE FROM album",
        "UPDATE album SET title = 'x'",
        "INSERT INTO album SELECT * FROM album",
        "DROP TABLE album",
        "TRUNCATE album",
        "COPY album TO '/tmp/x'",
        "SET statement_timeout = 0",
        "EXPLAIN ANALYZE SELECT 1",
        "DO $$ BEGIN END $$",
        "CALL something()",
        "BEGIN",
        "WITH gone AS (DELETE FROM album RETURNING *) SELECT * FROM gone",
        "SELECT * INTO copy FROM album",
        "SELECT * FROM album FOR UPDATE",
        "SELECT * FROM secret",
        "SELECT * FROM pg_catalog.pg_authid",
        "SELECT * FROM pg_stat_activity",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM other.public.album",
        "WITH pg_authid AS (SELECT * FROM pg_authid) SELECT * FROM pg_authid",
        "SELECT pg_sleep(10)",
        "SELECT PG_CATALOG.pg_sleep(10)",
        'SELECT "pg_sleep"(10)',
        "SELECT name FROM artist ORDER BY pg_sleep(1)",
        "SELECT * FROM pg_read_file('/etc/passwd')",
        "SELECT set_config('statement_timeout', '0', false)",
        "SELECT query_to_xml('SELECT 1', true, true, '')",
        "SELECT version()",
        "SELECT current_user",
        "SELECT repeat('x', 1000000000)",
        "SELECT lpad('x', 1000000000)",
        "SELECT format('%1000000000s', 'x')",
        "SELECT * FROM generate_series(1, 1000000000)",
        "WITH RECURSIVE t AS (SELECT 'x' s UNION ALL SELECT s || s FROM t) SELECT * FROM t",
        "SELECT 'album'::regclass",
        "SELECT $1",
        "SELECT " + "(" * 2000 + "1" + ")" * 2000,
        "SELECT '" + "x" * MAX_SQL_CHARS + "'",
    ],
)
def test_refuses_everything_else(sql):
    with pytest.raises(UnsafeSql):
        check_sql(sql, TABLES)


def test_reports_real_tables_and_drops_comments():
    checked = check_sql(
        "WITH a AS (SELECT * FROM Album) /* hidden */ SELECT * FROM a JOIN artist USING (artist_id)",
        TABLES,
    )
    assert sorted(checked.tables) == ["album", "artist"]
    assert "hidden" not in checked.sql
