from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database

SessionStatus = Literal["active", "finished"]


@dataclass(frozen=True)
class StudySession:
    id: str
    learner_id: str
    status: SessionStatus
    created_at: str
    updated_at: str


def _to_session(row: aiosqlite.Row) -> StudySession:
    return StudySession(
        id=row["id"],
        learner_id=row["learner_id"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SessionRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def _insert(self, conn: aiosqlite.Connection, learner_id: str) -> StudySession:
        now = to_iso(self._clock())
        session = StudySession(uuid4().hex, learner_id, "active", now, now)
        await conn.execute(
            "INSERT INTO sessions (id, learner_id, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (session.id, learner_id, session.status, now, now),
        )
        return session

    async def create(self, learner_id: str) -> StudySession:
        async with self._db.transaction() as conn:
            return await self._insert(conn, learner_id)

    async def get_or_create_active(self, learner_id: str) -> tuple[StudySession, bool]:
        """Return the active session, or start one. The flag is True only for the call that created it."""
        async with self._db.transaction() as conn:
            row = await (
                await conn.execute(
                    "SELECT * FROM sessions WHERE learner_id = ? AND status = 'active' "
                    "ORDER BY created_at DESC LIMIT 1",
                    (learner_id,),
                )
            ).fetchone()
            if row:
                return _to_session(row), False
            return await self._insert(conn, learner_id), True

    async def get(self, learner_id: str, session_id: str) -> StudySession | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM sessions WHERE learner_id = ? AND id = ?", (learner_id, session_id)
            )
            row = await cursor.fetchone()
        return _to_session(row) if row else None

    async def get_active(self, learner_id: str) -> StudySession | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM sessions WHERE learner_id = ? AND status = 'active' "
                "ORDER BY created_at DESC LIMIT 1",
                (learner_id,),
            )
            row = await cursor.fetchone()
        return _to_session(row) if row else None

    async def mark_finished(self, learner_id: str, session_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute(
                "UPDATE sessions SET status = 'finished', updated_at = ? WHERE learner_id = ? AND id = ?",
                (to_iso(self._clock()), learner_id, session_id),
            )

    async def list_ids(self, learner_id: str) -> list[str]:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT id FROM sessions WHERE learner_id = ?", (learner_id,))
            rows = await cursor.fetchall()
        return [row["id"] for row in rows]

    async def delete_all(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM sessions WHERE learner_id = ?", (learner_id,))
