from dataclasses import dataclass
from uuid import uuid4

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database
from study_tutor.errors import ConflictError


@dataclass(frozen=True)
class Learner:
    id: str
    username: str
    password_hash: str
    created_at: str


def _to_learner(row: aiosqlite.Row) -> Learner:
    return Learner(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        created_at=row["created_at"],
    )


class LearnerRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(self, username: str, password_hash: str) -> Learner:
        learner = Learner(
            id=uuid4().hex,
            username=username,
            password_hash=password_hash,
            created_at=to_iso(self._clock()),
        )
        async with self._db.transaction() as conn:
            try:
                await conn.execute(
                    "INSERT INTO learners (id, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
                    (learner.id, learner.username, learner.password_hash, learner.created_at),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError("That username is already taken.") from exc
        return learner

    async def get(self, learner_id: str) -> Learner | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM learners WHERE id = ?", (learner_id,))
            row = await cursor.fetchone()
        return _to_learner(row) if row else None

    async def get_by_username(self, username: str) -> Learner | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM learners WHERE username = ?", (username,))
            row = await cursor.fetchone()
        return _to_learner(row) if row else None

    async def delete(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM learners WHERE id = ?", (learner_id,))
