from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database
from study_tutor.errors import NotFoundError
from study_tutor.tutor.scheduling import MASTERY_THRESHOLD, ReviewState, next_review

MAX_MISCONCEPTIONS = 5


@dataclass(frozen=True)
class QuestionScore:
    question_index: int
    kind: Literal["mcq", "short"]
    score: float


@dataclass(frozen=True)
class TopicResult:
    session_id: str
    topic_id: str
    scores: tuple[QuestionScore, ...]
    misconceptions: tuple[str, ...]

    @property
    def score(self) -> float:
        return sum(s.score for s in self.scores) / len(self.scores) if self.scores else 0.0


@dataclass(frozen=True)
class TopicProgress:
    topic_id: str
    position: int
    title: str
    summary: str
    attempts: int
    last_score: float | None
    best_score: float | None
    mastered: bool
    review: ReviewState
    due_at: str | None
    last_studied_at: str | None
    misconceptions: tuple[str, ...]


_SELECT_TOPICS = """
SELECT t.id, t.position, t.title, t.summary, p.attempts, p.last_score, p.best_score, p.mastered,
       p.easiness, p.repetitions, p.interval_days, p.due_at, p.last_studied_at
FROM topics t
JOIN topic_progress p ON p.topic_id = t.id AND p.learner_id = t.learner_id
WHERE t.learner_id = ?
"""


async def _select_topics(
    conn: aiosqlite.Connection, learner_id: str, topic_id: str | None = None
) -> list[TopicProgress]:
    sql = _SELECT_TOPICS + (" AND t.id = ?" if topic_id else "") + " ORDER BY t.position"
    params: tuple[str, ...] = (learner_id, topic_id) if topic_id else (learner_id,)
    rows = await (await conn.execute(sql, params)).fetchall()
    found: dict[str, list[str]] = defaultdict(list)
    cursor = await conn.execute(
        "SELECT topic_id, description FROM misconceptions WHERE learner_id = ? ORDER BY id DESC",
        (learner_id,),
    )
    for row in await cursor.fetchall():
        if len(found[row["topic_id"]]) < MAX_MISCONCEPTIONS:
            found[row["topic_id"]].append(row["description"])
    return [
        TopicProgress(
            topic_id=row["id"],
            position=row["position"],
            title=row["title"],
            summary=row["summary"],
            attempts=row["attempts"],
            last_score=row["last_score"],
            best_score=row["best_score"],
            mastered=bool(row["mastered"]),
            review=ReviewState(row["easiness"], row["repetitions"], row["interval_days"]),
            due_at=row["due_at"],
            last_studied_at=row["last_studied_at"],
            misconceptions=tuple(found[row["id"]]),
        )
        for row in rows
    ]


class ProgressRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def list_topics(self, learner_id: str) -> list[TopicProgress]:
        async with self._db.transaction() as conn:
            return await _select_topics(conn, learner_id)

    async def get_topic(self, learner_id: str, topic_id: str) -> TopicProgress | None:
        async with self._db.transaction() as conn:
            found = await _select_topics(conn, learner_id, topic_id)
        return found[0] if found else None

    async def record_topic_result(self, learner_id: str, result: TopicResult) -> TopicProgress | None:
        if not result.scores:
            raise ValueError("A topic result needs at least one question score")
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT 1 FROM attempts WHERE learner_id = ? AND session_id = ? AND topic_id = ? LIMIT 1",
                (learner_id, result.session_id, result.topic_id),
            )
            if await cursor.fetchone():
                return None
            current = await _select_topics(conn, learner_id, result.topic_id)
            if not current:
                raise NotFoundError("That topic no longer exists in your syllabus.")
            topic = current[0]
            now = self._clock()
            score = result.score
            review = next_review(topic.review, score)
            best = score if topic.best_score is None else max(score, topic.best_score)
            await conn.execute(
                """UPDATE topic_progress
                   SET attempts = attempts + 1, last_score = ?, best_score = ?, mastered = ?,
                       easiness = ?, repetitions = ?, interval_days = ?, due_at = ?, last_studied_at = ?
                   WHERE learner_id = ? AND topic_id = ?""",
                (
                    score,
                    best,
                    int(score >= MASTERY_THRESHOLD),  # latest score, so a later slip makes it eligible again
                    review.easiness,
                    review.repetitions,
                    review.interval_days,
                    to_iso(now + timedelta(days=review.interval_days)),
                    to_iso(now),
                    learner_id,
                    result.topic_id,
                ),
            )
            await conn.executemany(
                """INSERT INTO attempts
                   (learner_id, session_id, topic_id, question_index, question_kind, score, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        learner_id,
                        result.session_id,
                        result.topic_id,
                        s.question_index,
                        s.kind,
                        s.score,
                        to_iso(now),
                    )
                    for s in result.scores
                ],
            )
            if score >= MASTERY_THRESHOLD:
                await conn.execute(
                    "DELETE FROM misconceptions WHERE learner_id = ? AND topic_id = ?",
                    (learner_id, result.topic_id),
                )
            for description in dict.fromkeys(result.misconceptions):
                await conn.execute(
                    """INSERT INTO misconceptions (learner_id, topic_id, description, created_at)
                       SELECT ?, ?, ?, ?
                       WHERE NOT EXISTS (
                           SELECT 1 FROM misconceptions
                           WHERE learner_id = ? AND topic_id = ? AND description = ?)""",
                    (
                        learner_id,
                        result.topic_id,
                        description,
                        to_iso(now),
                        learner_id,
                        result.topic_id,
                        description,
                    ),
                )
            updated = await _select_topics(conn, learner_id, result.topic_id)
        return updated[0]

    async def reset(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM attempts WHERE learner_id = ?", (learner_id,))
            await conn.execute("DELETE FROM misconceptions WHERE learner_id = ?", (learner_id,))
            await conn.execute(
                """UPDATE topic_progress
                   SET attempts = 0, last_score = NULL, best_score = NULL, mastered = 0,
                       easiness = 2.5, repetitions = 0, interval_days = 0, due_at = NULL,
                       last_studied_at = NULL
                   WHERE learner_id = ?""",
                (learner_id,),
            )
