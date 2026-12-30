"""The whole app against the real database, with a scripted model."""

import json

import pytest
from fastapi.testclient import TestClient

from app.ai import AiUnavailable, Draft
from app.limits import DailyCap, RateLimit
from app.main import app
from tests.helpers import READER_URL


@pytest.fixture(scope="module")
def running_app():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("DATABASE_URL", READER_URL)
        env.delenv("CAP_FILE", raising=False)
        with TestClient(app) as client:
            yield client


@pytest.fixture
def client(running_app):
    app.state.rate = RateLimit(1000)
    app.state.cap = DailyCap(":memory:", 1000)
    return running_app


class ScriptedAi:
    def __init__(self, *drafts):
        self.drafts = list(drafts)
        self.seen = []

    async def complete(self, messages):
        self.seen.append(messages)
        draft = self.drafts.pop(0)
        if isinstance(draft, Exception):
            raise draft
        return draft


def sql(text):
    return Draft(action="answer", sql=text, message="Here it is.")


def ask(client, *drafts, question="How many artists?"):
    app.state.ai = ScriptedAi(*drafts)
    response = client.post("/api/ask", json={"question": question})
    assert response.status_code == 200
    events = [e.split("\n") for e in response.text.strip().split("\n\n")]
    return [(e[0].removeprefix("event: "), json.loads(e[1].removeprefix("data: "))) for e in events]


def test_answers_a_question(client):
    steps = ask(client, sql("SELECT count(*) AS n FROM artist"))
    assert [kind for kind, _ in steps] == ["sql", "result"]
    assert steps[0][1]["tables"] == ["artist"]
    assert steps[1][1]["rows"] == [[275]]


def test_retries_once_with_the_database_error(client):
    steps = ask(client, sql("SELECT nme FROM artist"), sql("SELECT count(*) FROM artist"))
    assert [kind for kind, _ in steps] == ["sql", "retry", "sql", "result"]
    assert "nme" in app.state.ai.seen[1][-1]["content"]


def test_gives_up_after_one_retry(client):
    steps = ask(client, sql("DROP TABLE artist"), sql("DELETE FROM artist"), sql("SELECT 1"))
    assert [kind for kind, _ in steps] == ["retry", "failed"]
    assert len(app.state.ai.drafts) == 1


@pytest.mark.parametrize("action", ["clarify", "refuse"])
def test_can_ask_or_refuse(client, action):
    steps = ask(client, Draft(action=action, sql="", message="Best by what?"))
    assert steps == [(action, {"message": "Best by what?"})]


def test_the_daily_cap_counts_retries_and_stops_model_calls(client):
    app.state.cap = DailyCap(":memory:", 1)
    steps = ask(client, sql("SELECT nme FROM artist"), sql("SELECT 1"))
    assert steps[-1][0] == "failed" and "used up" in steps[-1][1]["message"]
    assert len(app.state.ai.seen) == 1


def test_model_outage_is_explained(client):
    steps = ask(client, AiUnavailable("HTTP 502"))
    assert steps[0][0] == "failed" and "502" not in steps[0][1]["message"]


def test_typed_sql(client):
    ok = client.post("/api/sql", json={"sql": "SELECT name FROM track ORDER BY track_id"}).json()
    assert len(ok["rows"]) == 200 and ok["truncated"]
    for bad in [
        "DROP TABLE artist",
        "SELECT pg_sleep(9)",
        "SELECT email FROM customer",
        "SELECT 1/0",
    ]:
        assert client.post("/api/sql", json={"sql": bad}).status_code == 400


@pytest.mark.parametrize(
    "expression",
    [
        "make_date(2024, 1, 31)",
        "to_timestamp('2024', 'YYYY')",
        "to_char(max(invoice_date), 'YYYY-MM')",
        "date_trunc('month', max(invoice_date))",
        "max(invoice_date) - min(invoice_date)",
        "bool_or(total > 1)",
        "bool_and(total > 1)",
        "var_pop(total)",
        "log(100)",
        "log(2, 8)",
        "reverse('abc')",
        "strpos('abc', 'b')",
        "string_agg(DISTINCT billing_country, ', ')",
    ],
)
def test_ordinary_functions_survive_the_checker(client, expression):
    # The parser renames some functions, so a plain name in the list isn't proof that it works.
    response = client.post("/api/sql", json={"sql": f"SELECT {expression} FROM invoice"})
    assert response.status_code == 200, response.json()


def test_a_slow_query_is_stopped(client):
    slow = (
        "SELECT count(*) FROM track a, track b, track c WHERE a.name < b.name AND b.name < c.name"
    )
    response = client.post("/api/sql", json={"sql": slow})
    assert response.status_code == 400 and "too long" in response.json()["detail"]


def test_one_huge_row_is_refused(client):
    glue = " || ".join(["s"] * 8)
    huge = f"""WITH a AS (SELECT string_agg(name, ',') AS s FROM track),
               b AS (SELECT {glue} AS s FROM a) SELECT s FROM b"""
    response = client.post("/api/sql", json={"sql": huge})
    assert response.status_code == 400 and "too large" in response.json()["detail"]


def test_eating_memory_fails_without_crashing_the_database(client):
    layers = ["a AS (SELECT string_agg(name, ',') AS s FROM track)"]
    for old, new in ["ab", "bc", "cd", "de"]:
        layers.append(f"{new} AS (SELECT {' || '.join(['s'] * 8)} AS s FROM {old})")
    attack = f"WITH {', '.join(layers)} SELECT s FROM e"
    response = client.post("/api/sql", json={"sql": attack})
    assert response.status_code == 400 and "memory" in response.json()["detail"]
    assert client.post("/api/sql", json={"sql": "SELECT 1"}).status_code == 200


def test_rate_limit(client):
    app.state.rate = RateLimit(1)
    assert client.post("/api/sql", json={"sql": "SELECT 1"}).status_code == 200
    assert client.post("/api/sql", json={"sql": "SELECT 1"}).status_code == 429


def test_hidden_columns_are_not_in_the_schema(client):
    columns = {c for t in client.get("/api/schema").json() for c in t["columns"]}
    assert "country" in columns
    assert not columns & {"email", "phone", "address", "birth_date", "billing_address"}
