from datetime import UTC, datetime, timedelta

from study_tutor.tutor.recommend import Recommendation, TopicStatus, recommend_next

NOW = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)


def status(
    topic_id: str,
    position: int,
    *,
    attempts: int = 0,
    last_score: float | None = None,
    mastered: bool = False,
    due_in_days: float | None = None,
) -> TopicStatus:
    due = NOW + timedelta(days=due_in_days) if due_in_days is not None else None
    return TopicStatus(topic_id, position, attempts, last_score, mastered, due)


def test_due_review_beats_new_topics() -> None:
    topics = [status("new", 0), status("old", 1, attempts=1, last_score=0.9, mastered=True, due_in_days=-1)]
    assert recommend_next(topics, NOW) == Recommendation("old", "review_due")


def test_earliest_due_review_first() -> None:
    topics = [
        status("a", 0, attempts=1, last_score=0.9, due_in_days=-1),
        status("b", 1, attempts=1, last_score=0.9, due_in_days=-3),
    ]
    assert recommend_next(topics, NOW) == Recommendation("b", "review_due")


def test_future_reviews_are_not_due() -> None:
    topics = [status("a", 0, attempts=1, last_score=0.9, mastered=True, due_in_days=2), status("b", 1)]
    assert recommend_next(topics, NOW) == Recommendation("b", "new")


def test_new_topics_follow_syllabus_order() -> None:
    assert recommend_next([status("b", 1), status("a", 0)], NOW) == Recommendation("a", "new")


def test_reinforce_weakest_unmastered_topic() -> None:
    topics = [
        status("a", 0, attempts=1, last_score=0.6, due_in_days=1),
        status("b", 1, attempts=1, last_score=0.3, due_in_days=1),
        status("c", 2, attempts=1, last_score=0.9, mastered=True, due_in_days=5),
    ]
    assert recommend_next(topics, NOW) == Recommendation("b", "reinforce")


def test_all_caught_up_returns_none() -> None:
    topics = [status("a", 0, attempts=1, last_score=0.9, mastered=True, due_in_days=3)]
    assert recommend_next(topics, NOW) is None


def test_excluded_topics_are_skipped() -> None:
    topics = [status("a", 0), status("b", 1)]
    assert recommend_next(topics, NOW, exclude={"a"}) == Recommendation("b", "new")
    assert recommend_next(topics, NOW, exclude={"a", "b"}) is None
