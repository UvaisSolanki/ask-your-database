"""Would sending the model only the relevant tables work? Free to measure: the reference SQL
already says which tables each question needs.

python -m evals.table_selection

Picks tables whose name or columns share a word with the question, then adds the tables on the
shortest path between them, so the picked ones can be joined.
"""

import asyncio
import os
import re
from collections import deque
from itertools import combinations

from app.checker import check_sql
from app.database import Table, connect, read_schema
from evals.run import LOCAL_DATABASE, load_questions


def words(text: str) -> set[str]:
    found = re.findall(r"[a-z]+", text.lower().replace("_", " "))
    return {w.removesuffix("s") for w in found} - {"id", "name", "first", "last", "title", "total"}


def path(schema: dict[str, Table], start: str, end: str) -> list[str]:
    near: dict[str, set[str]] = {name: set() for name in schema}
    for table in schema.values():
        for _, other, _ in table.links:
            near[table.name].add(other)
            near[other].add(table.name)
    queue, seen = deque([[start]]), {start}
    while queue:
        route = queue.popleft()
        if route[-1] == end:
            return route
        for step in sorted(near[route[-1]] - seen):
            seen.add(step)
            queue.append([*route, step])
    return []


def select_tables(question: str, schema: dict[str, Table]) -> set[str]:
    asked = words(question)
    picked = {
        t.name
        for t in schema.values()
        if asked & words(" ".join([t.name, *(c for c, _ in t.columns)]))
    }
    joined = [path(schema, a, b) for a, b in combinations(sorted(picked), 2)]
    return picked.union(*joined) or set(schema)


async def main() -> None:
    pool = await connect(os.environ.get("DATABASE_URL", LOCAL_DATABASE))
    schema = await read_schema(pool)
    await pool.close()
    questions = [q for q in load_questions() if q["split"] == "dev" and "sql" in q]
    complete, sizes = 0, []
    for q in questions:
        needed = set(check_sql(q["sql"], set(schema)).tables)
        picked = select_tables(q["ask"], schema)
        sizes.append(len(picked))
        complete += needed <= picked
        if not needed <= picked:
            print(f"{q['id']} would miss {', '.join(sorted(needed - picked))}: {q['ask']}")
    everything = sum(len(t.describe()) for t in schema.values())
    print(f"\nAll needed tables picked for {complete} of {len(questions)} dev questions.")
    print(f"{sum(sizes) / len(sizes):.1f} of {len(schema)} tables picked on average.")
    print(f"Sending every table takes {everything} characters, about {everything // 4} tokens.")


if __name__ == "__main__":
    asyncio.run(main())
