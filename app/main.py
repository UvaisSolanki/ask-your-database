import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

import asyncpg
import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.ai import AiClient, AiUnavailable, Draft, Messages
from app.checker import MAX_SQL_CHARS, UnsafeSql, check_sql
from app.database import QueryFailed, Result, connect, read_schema, run_query
from app.limits import DailyCap, RateLimit
from app.pipeline import answer

log = logging.getLogger("uvicorn.error")


# TimeoutError is an OSError. It means every connection stayed busy.
DATABASE_DOWN = (asyncpg.PostgresError, asyncpg.InterfaceError, OSError)


class CapReached(Exception):
    pass


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    env = os.environ
    app.state.pool = await connect(env["DATABASE_URL"])
    app.state.schema = await read_schema(app.state.pool)
    app.state.rate = RateLimit(int(env.get("REQUESTS_PER_MINUTE", "10")))
    app.state.cap = DailyCap(
        env.get("CAP_FILE", ":memory:"), int(env.get("AI_CALLS_PER_DAY", "80"))
    )
    async with httpx.AsyncClient() as http:
        app.state.ai = AiClient(
            http, env.get("AI_BASE_URL", ""), env.get("AI_API_KEY", ""), env.get("AI_MODEL", "")
        )
        yield
    await app.state.pool.close()


app = FastAPI(title="Ask Your Database", lifespan=lifespan)


def limit_visitor(request: Request) -> None:
    if not request.app.state.rate.allow(request.client.host if request.client else ""):
        raise HTTPException(429, "Too many requests. Wait a minute.", {"Retry-After": "60"})


Limited = Depends(limit_visitor)


class Question(BaseModel):
    question: Annotated[str, Field(min_length=3, max_length=500)]


class Sql(BaseModel):
    sql: Annotated[str, Field(min_length=1, max_length=MAX_SQL_CHARS)]


def cell(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value if value is None or isinstance(value, bool | int | float | str) else str(value)


def as_json(result: Result) -> dict[str, Any]:
    rows = [[cell(v) for v in row] for row in result.rows]
    return {"columns": result.columns, "rows": rows, "truncated": result.truncated}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/schema")
async def schema(request: Request) -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "columns": [name for name, _ in t.columns],
            "links": [other for _, other, _ in t.links],
        }
        for t in request.app.state.schema.values()
    ]


@app.post("/api/sql", dependencies=[Limited])
async def run_sql(body: Sql, request: Request) -> dict[str, Any]:
    """Run SQL typed by a person, through the same checks as SQL written by the model."""
    state = request.app.state
    try:
        checked = check_sql(body.sql, set(state.schema))
        result = await run_query(state.pool, checked.sql)
    except (UnsafeSql, QueryFailed) as e:
        raise HTTPException(400, str(e)) from None
    except DATABASE_DOWN as e:
        log.error("database unavailable: %s", type(e).__name__)
        raise HTTPException(503, "The database isn't available. Try again soon.") from None
    return {"sql": checked.sql, "tables": checked.tables, **as_json(result)}


@app.post("/api/ask", dependencies=[Limited])
async def ask(body: Question, request: Request) -> StreamingResponse:
    """Server-sent events, one per step, so the page can show progress."""
    state = request.app.state

    async def complete(messages: Messages) -> Draft:
        if not state.cap.spend():
            raise CapReached
        return await state.ai.complete(messages)

    async def events() -> AsyncIterator[str]:
        try:
            async for kind, value in answer(body.question, state.schema, state.pool, complete):
                if kind == "sql":
                    data = {"sql": value.sql, "tables": value.tables}
                elif kind == "result":
                    data = {**as_json(value[0]), "message": value[1]}
                else:
                    data = {"message": value}
                yield event(kind, data)
        except CapReached:
            yield event("failed", {"message": "Today's free questions are used up. Try tomorrow."})
        except AiUnavailable as e:
            log.warning("model call failed: %s", e)
            yield event(
                "failed", {"message": "The AI model isn't available. Try again in a minute."}
            )
        except DATABASE_DOWN as e:
            log.error("database unavailable: %s", type(e).__name__)
            yield event("failed", {"message": "The database isn't available. Try again soon."})

    return StreamingResponse(events(), media_type="text/event-stream")


def event(kind: str, data: dict[str, Any]) -> str:
    return f"event: {kind}\ndata: {json.dumps(data)}\n\n"


web = Path(__file__).parent.parent / "web" / "dist"
if web.is_dir():
    app.mount("/", StaticFiles(directory=web, html=True))
