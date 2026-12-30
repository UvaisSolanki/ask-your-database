"""Turns a question into a prompt, and the model's reply into a Draft."""

from collections.abc import Awaitable, Callable
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from app.database import Table

RULES = """You turn questions about a music shop's PostgreSQL database into SQL.

Reply with one of these actions:
- "answer": put one SELECT statement in sql, and one short sentence saying what it shows in message.
- "clarify": the question could mean clearly different things. Ask one short question in message.
- "refuse": the tables can't answer it, or it asks to change data. Say why in message.
Leave sql empty unless the action is "answer". Never guess at data that isn't in the tables.

Rules for the SQL:
- Use only the tables and columns below. Name the columns you need, never use *.
- Return only what was asked for. Keep first and last names as separate columns.
- Use LIMIT only if the question asks for a number of rows or a single best one.
- No WITH RECURSIVE.

Tables, with the columns that link to other tables:
"""

# About conventions, not about the evaluation questions. tests/test_evals.py checks for overlap.
EXAMPLES = """
Examples:

Question: How much money did each composer's tracks bring in? Show the top 4.
SQL: SELECT t.composer, SUM(il.unit_price * il.quantity) AS revenue FROM invoice_line il JOIN track t ON t.track_id = il.track_id WHERE t.composer IS NOT NULL GROUP BY t.composer ORDER BY revenue DESC LIMIT 4

Question: What is the longest track on each playlist?
SQL: SELECT playlist, track FROM (SELECT p.name AS playlist, t.name AS track, ROW_NUMBER() OVER (PARTITION BY p.playlist_id ORDER BY t.milliseconds DESC) AS place FROM playlist p JOIN playlist_track pt ON pt.playlist_id = p.playlist_id JOIN track t ON t.track_id = pt.track_id) ranked WHERE place = 1

Question: What share of tracks are videos, as a percentage?
SQL: SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE m.name ILIKE '%video%') / COUNT(*), 2) AS percentage FROM track t JOIN media_type m ON m.media_type_id = t.media_type_id

Question: Which cities have customers but no employees?
SQL: SELECT DISTINCT c.city FROM customer c WHERE NOT EXISTS (SELECT 1 FROM employee e WHERE e.city = c.city)
"""


class Draft(BaseModel):
    action: Literal["answer", "clarify", "refuse"]
    sql: str
    message: str


class AiUnavailable(Exception):
    pass


Messages = list[dict[str, str]]
Complete = Callable[[Messages], Awaitable[Draft]]


def first_messages(question: str, schema: dict[str, Table], examples: bool = True) -> Messages:
    tables = "\n".join(t.describe() for t in schema.values())
    system = RULES + tables + ("\n" + EXAMPLES if examples else "")
    return [{"role": "system", "content": system}, {"role": "user", "content": question}]


def retry_messages(messages: Messages, draft: Draft, error: str) -> Messages:
    return [
        *messages,
        {"role": "assistant", "content": draft.model_dump_json()},
        {"role": "user", "content": f"That query failed: {error}\nFix it, or refuse."},
    ]


def request_body(model: str, messages: Messages) -> dict:
    schema = Draft.model_json_schema() | {"additionalProperties": False}
    return {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "reasoning_effort": "low",
        "max_completion_tokens": 1500,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "draft", "strict": True, "schema": schema},
        },
    }


class AiClient:
    """Any OpenAI-compatible server: a relay, or a provider directly.

    The timeout is long because a relay may try several providers before it answers.
    """

    def __init__(self, http: httpx.AsyncClient, base_url: str, api_key: str, model: str):
        self.http = http
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.headers = {"Authorization": f"Bearer {api_key}"}
        self.model = model

    async def complete(self, messages: Messages) -> Draft:
        try:
            response = await self.http.post(
                self.url, json=request_body(self.model, messages), headers=self.headers, timeout=60
            )
            response.raise_for_status()
            return Draft.model_validate_json(response.json()["choices"][0]["message"]["content"])
        except httpx.HTTPStatusError as e:
            raise AiUnavailable(f"HTTP {e.response.status_code}") from None
        except (httpx.HTTPError, ValidationError, ValueError, LookupError) as e:
            raise AiUnavailable(type(e).__name__) from None
