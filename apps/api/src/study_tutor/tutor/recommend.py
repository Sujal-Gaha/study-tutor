from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from study_tutor.clock import from_iso
from study_tutor.db.progress import TopicProgress
from study_tutor.tutor.schemas import TopicReason


@dataclass(frozen=True)
class TopicStatus:
    topic_id: str
    position: int
    attempts: int
    last_score: float | None
    mastered: bool
    due_at: datetime | None


@dataclass(frozen=True)
class Recommendation:
    topic_id: str
    reason: TopicReason


def status_from_progress(topic: TopicProgress) -> TopicStatus:
    return TopicStatus(
        topic_id=topic.topic_id,
        position=topic.position,
        attempts=topic.attempts,
        last_score=topic.last_score,
        mastered=topic.mastered,
        due_at=from_iso(topic.due_at) if topic.due_at else None,
    )


def recommend_next(
    topics: Sequence[TopicStatus], now: datetime, exclude: Collection[str] = frozenset()
) -> Recommendation | None:
    candidates = [t for t in topics if t.topic_id not in exclude]

    due = [t for t in candidates if t.attempts > 0 and t.due_at is not None and t.due_at <= now]
    if due:
        first = min(due, key=lambda t: (t.due_at or now, t.position))
        return Recommendation(first.topic_id, "review_due")

    new = [t for t in candidates if t.attempts == 0]
    if new:
        return Recommendation(min(new, key=lambda t: t.position).topic_id, "new")

    weak = [t for t in candidates if not t.mastered]
    if weak:
        weakest = min(weak, key=lambda t: (t.last_score if t.last_score is not None else 0.0, t.position))
        return Recommendation(weakest.topic_id, "reinforce")

    return None
