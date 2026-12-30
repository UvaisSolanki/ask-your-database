"""Score the app on evals/questions.toml.

python -m evals.run                    replay recorded model answers: free and repeatable
python -m evals.run --live             ask the model for anything not recorded yet, and record it
python -m evals.run --live --fresh     ignore the recordings and record everything again
python -m evals.run --gate             exit with an error if a score is below evals/gate.toml
"""

import argparse
import asyncio
import hashlib
import json
import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

import asyncpg
import httpx

from app.ai import AiClient, AiUnavailable, Draft, Messages, request_body
from app.checker import check_sql
from app.database import connect, read_schema, run_query
from app.pipeline import answer
from evals.compare import same_result

HERE = Path(__file__).parent
LOCAL_DATABASE = "postgresql://reader:reader@127.0.0.1:15433/chinook"
DEFAULT_MODEL = "gpt-oss-20b"
VARIANTS = {
    "baseline": {"examples": False, "retry": False},
    "examples": {"examples": True, "retry": False},
    "baseline+retry": {"examples": False, "retry": True},
    "examples+retry": {"examples": True, "retry": True},
}
SHIPPED = "examples+retry"


@dataclass(frozen=True)
class Score:
    id: str
    split: str
    correct: bool
    outcome: str

    @property
    def level(self) -> str:
        return self.id.split("-")[0]


def load_questions() -> list[dict]:
    return tomllib.loads((HERE / "questions.toml").read_text("utf8"))["question"]


class Recorder:
    """Answers from recordings/<model>.json. The key covers the whole request, so changing the prompt,
    model or settings means recording again: old answers can't be passed off as new ones."""

    def __init__(
        self, model: str, live: AiClient | None = None, fresh: bool = False, pause: float = 8
    ):
        self.model = model
        self.live = live
        self.pause = pause
        self.file = HERE / "recordings" / f"{model.replace('/', '_')}.json"
        text = self.file.read_text("utf8") if self.file.exists() and not fresh else "{}"
        self.saved: dict[str, dict] = json.loads(text)
        self.calls = 0

    async def complete(self, messages: Messages) -> Draft:
        body = json.dumps(request_body(self.model, messages), sort_keys=True)
        key = hashlib.sha256(body.encode()).hexdigest()[:20]
        if key not in self.saved:
            if not self.live:
                sys.exit("No recorded answer for this prompt. Run: python -m evals.run --live")
            self.saved[key] = (await self.ask_patiently(messages)).model_dump()
            self.file.write_text(
                json.dumps(self.saved, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                "utf8",
                newline="\n",
            )
        return Draft(**self.saved[key])

    async def ask_patiently(self, messages: Messages) -> Draft:
        """Free tiers allow only a few requests a minute, so wait and try again."""
        for wait in (20, 40, 60, None):
            try:
                self.calls += 1
                draft = await self.live.complete(messages)
                await asyncio.sleep(self.pause)
                return draft
            except AiUnavailable as e:
                if wait is None:
                    sys.exit(f"The model isn't answering ({e}). Answers so far are saved.")
                print(f"  model unavailable ({e}), waiting {wait}s", flush=True)
                await asyncio.sleep(wait)


async def score(question: dict, schema: dict, pool: asyncpg.Pool, complete, options: dict) -> Score:
    kind = value = None
    async for kind, value in answer(question["ask"], schema, pool, complete, **options):
        pass
    if question.get("expect") == "no_answer":
        correct = kind in ("clarify", "refuse")
    elif kind == "result":
        expected = await run_query(pool, check_sql(question["sql"], set(schema)).sql)
        rows = value[0].rows
        correct = same_result(expected.rows, rows, question.get("ordered", False))
        kind = "right"
        if not correct:
            kind = f"got {len(rows)} rows {rows[:2]}, expected {len(expected.rows)} {expected.rows[:2]}"
    else:
        correct = False
        kind = f"{kind}: {value}"
    return Score(question["id"], question["split"], correct, kind)


def report(scores: list[Score]) -> dict[str, float]:
    print(
        "\n| Split | easy | medium | hard | should not answer | Total |\n|---|---|---|---|---|---|"
    )
    totals = {}
    for split in dict.fromkeys(s.split for s in scores):
        cells = []
        for level in ("easy", "medium", "hard", "none", ""):
            group = [s for s in scores if s.split == split and level in ("", s.level)]
            cells.append(f"{sum(s.correct for s in group)}/{len(group)}")
        group = [s for s in scores if s.split == split]
        totals[split] = sum(s.correct for s in group) / len(group)
        print(f"| {split} | " + " | ".join(cells) + f" ({totals[split]:.0%}) |")
    return totals


async def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--pause", type=float, default=8, help="seconds between live calls")
    parser.add_argument("--gate", action="store_true")
    # Not taken from AI_MODEL: that may be a route that switches model when one fails, and a score
    # only means something for one model.
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--split", choices=["dev", "held_out"])
    parser.add_argument("--variant", choices=VARIANTS, default=SHIPPED)
    args = parser.parse_args()
    if args.fresh and not args.live:
        parser.error("--fresh needs --live")

    env = os.environ
    model = args.model
    pool = await connect(env.get("DATABASE_URL", LOCAL_DATABASE))
    schema = await read_schema(pool)
    questions = [q for q in load_questions() if args.split in (None, q["split"])]
    async with httpx.AsyncClient() as http:
        live = AiClient(http, env["AI_BASE_URL"], env["AI_API_KEY"], model) if args.live else None
        recorder = Recorder(model, live, args.fresh, args.pause)
        scores = []
        for question in questions:
            s = await score(question, schema, pool, recorder.complete, VARIANTS[args.variant])
            scores.append(s)
            if not s.correct:
                print(f"WRONG {s.id}: {question['ask']}\n      {s.outcome}", flush=True)
    await pool.close()
    totals = report(scores)
    print(f"\n{args.variant}, {model}, {recorder.calls} live calls")

    if args.gate:
        minimum = tomllib.loads((HERE / "gate.toml").read_text("utf8"))
        low = {s: t for s, t in totals.items() if t < minimum[s]}
        if low:
            sys.exit(f"GATE FAILED: {low} is below {minimum}")
        print("Gate passed.")


if __name__ == "__main__":
    asyncio.run(main())
