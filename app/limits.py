import sqlite3
import time
from collections import defaultdict, deque
from datetime import UTC, datetime


class RateLimit:
    """At most `limit` requests per visitor in any `window` seconds."""

    # ponytail: in memory, so it assumes one server process. Move to Redis to run several.
    def __init__(self, limit: int, window: float = 60):
        self.limit = limit
        self.window = window
        self.seen: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, visitor: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if len(self.seen) > 10_000:
            self.seen = defaultdict(
                deque, {v: t for v, t in self.seen.items() if t and t[-1] > now - self.window}
            )
        times = self.seen[visitor]
        while times and times[0] <= now - self.window:
            times.popleft()
        if len(times) >= self.limit:
            return False
        times.append(now)
        return True


class DailyCap:
    """At most `limit` model calls per UTC day, for everyone together. Survives a restart."""

    def __init__(self, path: str, limit: int):
        self.limit = limit
        # Only the event loop uses this, but it may run in a different thread from startup.
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS calls (day TEXT PRIMARY KEY, n INTEGER)")

    def spend(self, day: str | None = None) -> bool:
        if self.limit <= 0:
            return False
        day = day or datetime.now(UTC).date().isoformat()
        # One statement, so two requests can't both take the last call.
        done = self.db.execute(
            """INSERT INTO calls VALUES (?, 1)
               ON CONFLICT (day) DO UPDATE SET n = n + 1 WHERE n < ?""",
            (day, self.limit),
        )
        return done.rowcount == 1
