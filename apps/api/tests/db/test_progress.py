import pytest
from conftest import FixedClock, make_learner

from study_tutor.db.database import Database
from study_tutor.db.profiles import Profile, ProfileRepo
from study_tutor.db.progress import ProgressRepo, QuestionScore, TopicResult
from study_tutor.errors import NotFoundError
from study_tutor.tutor.recommend import Recommendation, recommend_next, status_from_progress

TOPICS = [("Variables", "Naming and storing values."), ("Loops", "Repeating work with for and while.")]


async def _profile(db: Database, clock: FixedClock, username: str = "ada") -> Profile:
    learner = await make_learner(db, clock, username)
    return await ProfileRepo(db, clock).create(learner.id, "Python", "Write small scripts", TOPICS)


def _result(
    topic_id: str,
    session_id: str = "S1",
    scores: tuple[float, ...] = (1.0, 1.0, 0.0),
    misconceptions: tuple[str, ...] = ("Thinks = compares values",),
) -> TopicResult:
    kinds = ("mcq", "mcq", "short")
    return TopicResult(
        session_id=session_id,
        topic_id=topic_id,
        scores=tuple(QuestionScore(i, kinds[i], s) for i, s in enumerate(scores)),
        misconceptions=misconceptions,
    )


async def test_new_topics_start_empty(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)

    topics = await ProgressRepo(db, clock).list_topics(profile.learner_id)

    assert [t.title for t in topics] == ["Variables", "Loops"]
    assert all(t.attempts == 0 and t.due_at is None and not t.mastered for t in topics)


async def test_record_topic_result_updates_progress(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    topic_id = profile.topics[0].id

    updated = await repo.record_topic_result(profile.learner_id, _result(topic_id))

    assert updated is not None
    assert updated.attempts == 1
    assert updated.last_score == pytest.approx(2 / 3)
    assert updated.best_score == pytest.approx(2 / 3)
    assert not updated.mastered
    assert updated.due_at == "2026-11-07T09:00:00+00:00"
    assert updated.last_studied_at == "2026-11-06T09:00:00+00:00"
    assert updated.misconceptions == ("Thinks = compares values",)


async def test_record_topic_result_is_idempotent(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    topic_id = profile.topics[0].id

    await repo.record_topic_result(profile.learner_id, _result(topic_id))
    second = await repo.record_topic_result(profile.learner_id, _result(topic_id))

    assert second is None
    topic = await repo.get_topic(profile.learner_id, topic_id)
    assert topic is not None and topic.attempts == 1


async def test_mastery_clears_old_misconceptions(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    topic_id = profile.topics[0].id
    await repo.record_topic_result(profile.learner_id, _result(topic_id, "S1"))

    updated = await repo.record_topic_result(
        profile.learner_id, _result(topic_id, "S2", scores=(1.0, 1.0, 1.0), misconceptions=())
    )

    assert updated is not None and updated.mastered
    assert updated.misconceptions == ()


async def test_mastery_follows_the_latest_score_not_the_best(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    mastered_topic, slipped_topic = profile.topics[0].id, profile.topics[1].id
    perfect, failed = (1.0, 1.0, 1.0), (0.0, 0.0, 0.0)
    await repo.record_topic_result(profile.learner_id, _result(mastered_topic, "S1", perfect, ()))
    await repo.record_topic_result(profile.learner_id, _result(slipped_topic, "S1", perfect, ()))

    slipped = await repo.record_topic_result(
        profile.learner_id, _result(slipped_topic, "S2", failed, ("Confuses for and while",))
    )

    assert slipped is not None
    assert (slipped.last_score, slipped.best_score, slipped.mastered) == (0.0, 1.0, False)
    assert slipped.misconceptions == ("Confuses for and while",)
    topics = await repo.list_topics(profile.learner_id)
    recommendation = recommend_next([status_from_progress(t) for t in topics], clock())
    assert recommendation == Recommendation(slipped_topic, "reinforce")

    recovered = await repo.record_topic_result(profile.learner_id, _result(slipped_topic, "S3", perfect, ()))
    assert recovered is not None and recovered.mastered and recovered.misconceptions == ()


async def test_misconceptions_are_deduplicated_and_capped(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    topic_id = profile.topics[0].id
    for session in range(4):
        await repo.record_topic_result(
            profile.learner_id,
            _result(
                topic_id,
                f"S{session}",
                scores=(0.0, 0.0, 0.0),
                misconceptions=(f"m{session}a", f"m{session}b", "repeat"),
            ),
        )

    topic = await repo.get_topic(profile.learner_id, topic_id)

    assert topic is not None
    assert topic.misconceptions == ("m3b", "m3a", "m2b", "m2a", "m1b")


async def test_progress_is_isolated_per_learner(db: Database, clock: FixedClock) -> None:
    ada = await _profile(db, clock, "ada")
    bob = await make_learner(db, clock, "bob")
    repo = ProgressRepo(db, clock)

    assert await repo.list_topics(bob.id) == []
    with pytest.raises(NotFoundError):
        await repo.record_topic_result(bob.id, _result(ada.topics[0].id))


async def test_reset_clears_scores(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    await repo.record_topic_result(profile.learner_id, _result(profile.topics[0].id))

    await repo.reset(profile.learner_id)

    topic = await repo.get_topic(profile.learner_id, profile.topics[0].id)
    assert topic is not None
    assert (topic.attempts, topic.last_score, topic.due_at, topic.misconceptions) == (0, None, None, ())
