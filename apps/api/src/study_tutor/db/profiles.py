from collections.abc import Sequence
from dataclasses import dataclass
from uuid import uuid4

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database
from study_tutor.errors import ConflictError


@dataclass(frozen=True)
class Topic:
    id: str
    position: int
    title: str
    summary: str


@dataclass(frozen=True)
class Profile:
    learner_id: str
    subject: str
    goals: str
    created_at: str
    topics: tuple[Topic, ...]


class ProfileRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(
        self, learner_id: str, subject: str, goals: str, topics: Sequence[tuple[str, str]]
    ) -> Profile:
        created_at = to_iso(self._clock())
        new_topics = tuple(
            Topic(id=uuid4().hex, position=position, title=title, summary=summary)
            for position, (title, summary) in enumerate(topics)
        )
        async with self._db.transaction() as conn:
            try:
                await conn.execute(
                    "INSERT INTO profiles (learner_id, subject, goals, created_at) VALUES (?, ?, ?, ?)",
                    (learner_id, subject, goals, created_at),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError(
                    "You already have a study profile. Start over from Settings to change subject."
                ) from exc
            await conn.executemany(
                "INSERT INTO topics (id, learner_id, position, title, summary) VALUES (?, ?, ?, ?, ?)",
                [(t.id, learner_id, t.position, t.title, t.summary) for t in new_topics],
            )
            await conn.executemany(
                "INSERT INTO topic_progress (learner_id, topic_id) VALUES (?, ?)",
                [(learner_id, t.id) for t in new_topics],
            )
        return Profile(learner_id, subject, goals, created_at, new_topics)

    async def get(self, learner_id: str) -> Profile | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM profiles WHERE learner_id = ?", (learner_id,))
            row = await cursor.fetchone()
            if row is None:
                return None
            cursor = await conn.execute(
                "SELECT id, position, title, summary FROM topics WHERE learner_id = ? ORDER BY position",
                (learner_id,),
            )
            topic_rows = await cursor.fetchall()
        return Profile(
            learner_id=row["learner_id"],
            subject=row["subject"],
            goals=row["goals"],
            created_at=row["created_at"],
            topics=tuple(
                Topic(id=r["id"], position=r["position"], title=r["title"], summary=r["summary"])
                for r in topic_rows
            ),
        )

    async def delete(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM topics WHERE learner_id = ?", (learner_id,))
            await conn.execute("DELETE FROM profiles WHERE learner_id = ?", (learner_id,))
