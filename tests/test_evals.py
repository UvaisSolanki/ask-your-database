from collections import Counter

import pytest

from app.ai import EXAMPLES
from app.checker import check_sql
from app.database import connect, read_schema, run_query
from evals.run import load_questions
from tests.helpers import READER_URL

QUESTIONS = load_questions()


def test_there_are_enough_questions_and_none_repeat():
    with_sql = [q for q in QUESTIONS if "sql" in q]
    assert len(with_sql) >= 50
    assert all(q["expect"] == "no_answer" for q in QUESTIONS if "sql" not in q)
    assert max(Counter(q["id"] for q in QUESTIONS).values()) == 1
    assert max(Counter(q["ask"] for q in QUESTIONS).values()) == 1
    assert {q["split"] for q in QUESTIONS} == {"dev", "held_out"}


def test_prompt_examples_do_not_give_away_answers():
    for q in QUESTIONS:
        assert q["ask"] not in EXAMPLES
        assert q.get("sql", "no sql") not in EXAMPLES


@pytest.fixture
async def pool():
    pool = await connect(READER_URL)
    yield pool
    await pool.close()


async def test_every_reference_query_passes_the_checker_unchanged_in_meaning(pool):
    schema = await read_schema(pool)
    for q in QUESTIONS:
        if "sql" not in q:
            continue
        result = await run_query(pool, check_sql(q["sql"], set(schema)).sql)
        original = [tuple(r) for r in await pool.fetch(q["sql"])]
        assert result.rows == original, q["id"]
        assert result.rows and not result.truncated, q["id"]
