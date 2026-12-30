# Ask Your Database

[![CI](https://github.com/UvaisSolanki/ask-your-database/actions/workflows/ci.yml/badge.svg)](https://github.com/UvaisSolanki/ask-your-database/actions/workflows/ci.yml)

Ask a database a question in plain English. A model writes the SQL, the app checks it, runs it with a
role that can only read, and shows the answer with the SQL beside it. If a question is unclear it
asks back, and if the data can't answer it, it says so.

![A question lighting up the tables it uses, then a chart and the SQL](docs/demo.gif)

(The recording uses scripted model replies.)

## Try it

You need Docker and a key for any OpenAI-compatible provider. Groq has a
[free plan](https://console.groq.com/keys).

```
Copy-Item .env.example .env
```

Fill in `.env` as its comments describe, then:

```
docker compose up -d --build --wait
```

Open <http://127.0.0.1:8100>. The data is [Chinook](https://github.com/lerocha/chinook-database), an
invented record shop with 11 tables ([licence](db/CHINOOK-LICENSE.md)).

## How it works

```mermaid
flowchart LR
    q[Question] --> m[Model writes SQL]
    m -->|unclear or impossible| a[Asks back or refuses]
    m --> c{Checker: one plain<br>SELECT, known tables}
    c --> db[(Postgres, as a role<br>that can only read)]
    db --> r[Table or chart, with the SQL]
    c -->|refused| x[Retry once with the error]
    db -->|error| x
    x --> m
```

## Safety

Every query is treated as hostile, whoever wrote it.

1. **The database role is the real protection.** It can read the sample tables and nothing else. It
   can't write, create anything, open other databases or see customers' contact details. Each query
   gets 3 seconds and 100 MB of memory.
2. **The checker** parses the SQL and accepts one SELECT over known tables with known functions.
   Postgres then runs SQL rebuilt from the parsed tree, so it only sees what was checked.
3. **Results** stop at 200 rows and 200,000 characters.
4. **Costs** are capped by a limit per visitor and a daily limit on model calls for everyone together.

`tests/test_database_role.py` attacks the role directly, with the checker out of the way.

## Accuracy

56 questions: 50 with reference SQL, and 6 that should not be answered. An answer is right if it returns
the same data as the reference, however the SQL is written. 18 questions were held out and never
used to improve the prompt.

| Model | Used for improving | Held out | Cost |
|---|---|---|---|
| **`gpt-oss-20b` on Groq (default)** | 37/38 (97%) | **17/18 (94%)** | Free plan |
| `claude-haiku-5-5` | 38/38 (100%) | 18/18 (100%) | about $0.0002 a question |
| `gpt-6-luna` | 38/38 (100%) | 17/18 (94%) | about $0.0002 a question |

Measured in December 2026. The prompt was only improved with the default model, which scored 33/38 (87%)
before the retry and the prompt examples. These are small sets, so treat the scores as rough: one question
apart is no real difference. Chinook is also a well-known sample that the models have probably seen in
training, so expect less on a private database.

The default model's two misses are the kind to watch for: valid SQL that ran and gave a wrong answer. Asked how many
customers never bought a jazz track, the app said 59, and the right answer is 27. That is why the
SQL is always shown.

Run it yourself, free, from recorded model answers:

```
uv run python -m evals.run
```

Add `--model claude-haiku-5-5` for another model. CI runs the default one and fails if either score drops below [evals/gate.toml](evals/gate.toml). To ask the real
model again, which takes about 20 minutes on a free plan:

```
uv run --env-file .env python -m evals.run --live --fresh
```

## Keep answering when a provider fails

Point the app at [LLM Relay](https://github.com/UvaisSolanki/llm-relay) and set `AI_MODEL=sql`. The relay
tries the free provider first and moves to a paid backup when it fails or its daily limit runs out. Give
the app its own relay key with a small budget, so the relay stops it at that amount.

## Put it online

On any server with Docker and a domain name pointing at it, set `SITE`, `AI_API_KEY`,
`POSTGRES_PASSWORD` and `READER_PASSWORD` in `.env`, then:

```
docker compose -f compose.yaml -f compose.prod.yaml up -d --build --wait
```

Caddy gets the HTTPS certificate and is the only thing reachable from outside.

## Develop

Needs [uv](https://docs.astral.sh/uv/), Node 24 and Docker.

```
docker compose up -d --wait db
uv sync
uv run pytest
```

For the page, start the whole stack, then run `npm install` and `npm run dev` in `web`.

| Path | Contents |
|---|---|
| `db/02-reader.sql` | The read-only role |
| `app/checker.py` | SQL checker |
| `app/pipeline.py` | Question to answer, step by step |
| `app/ai.py` | Prompt and model client |
| `evals/` | Questions, comparison and scoring |
| `web/` | The page |

The reasons behind the main choices are in [docs/DECISIONS.md](docs/DECISIONS.md).
