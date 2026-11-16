import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Self

import aiosqlite

from study_tutor.db.schema import SCHEMA
from study_tutor.tutor.scheduling import MASTERY_THRESHOLD


class Database:
    """One shared SQLite connection. All access is serialised through `transaction()`."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn
        self._lock = asyncio.Lock()

    @classmethod
    async def open(cls, path: str) -> Self:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON")
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.executescript(SCHEMA)
        # Rows from when mastery followed the best score can hold a stale flag; reset rows stay 0.
        await conn.execute(
            """UPDATE topic_progress SET mastered = (last_score >= ?)
               WHERE attempts > 0 AND mastered != (last_score >= ?)""",
            (MASTERY_THRESHOLD, MASTERY_THRESHOLD),
        )
        await conn.commit()
        return cls(conn)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        async with self._lock:
            try:
                yield self._conn
            except BaseException:
                await self._conn.rollback()
                raise
            else:
                await self._conn.commit()

    async def close(self) -> None:
        await self._conn.close()
