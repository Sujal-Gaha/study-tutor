import pytest
from conftest import FixedClock, make_learner

from study_tutor.db.database import Database
from study_tutor.db.profiles import ProfileRepo
from study_tutor.errors import ConflictError

TOPICS = [("Variables", "Naming and storing values."), ("Loops", "Repeating work with for and while.")]


async def test_create_and_get_profile(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    repo = ProfileRepo(db, clock)

    created = await repo.create(learner.id, "Python", "Write small scripts", TOPICS)

    fetched = await repo.get(learner.id)
    assert fetched == created
    assert [(t.position, t.title) for t in created.topics] == [(0, "Variables"), (1, "Loops")]


async def test_creates_default_progress_rows(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    await ProfileRepo(db, clock).create(learner.id, "Python", "Write small scripts", TOPICS)

    async with db.transaction() as conn:
        row = await (
            await conn.execute(
                "SELECT COUNT(*), SUM(attempts) FROM topic_progress WHERE learner_id = ?", (learner.id,)
            )
        ).fetchone()
    assert row is not None and tuple(row) == (2, 0)


async def test_second_profile_is_a_conflict(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    repo = ProfileRepo(db, clock)
    await repo.create(learner.id, "Python", "Write small scripts", TOPICS)

    with pytest.raises(ConflictError):
        await repo.create(learner.id, "Rust", "Systems programming", TOPICS)


async def test_profiles_are_isolated_per_learner(db: Database, clock: FixedClock) -> None:
    ada = await make_learner(db, clock, "ada")
    bob = await make_learner(db, clock, "bob")
    await ProfileRepo(db, clock).create(ada.id, "Python", "Write small scripts", TOPICS)

    assert await ProfileRepo(db, clock).get(bob.id) is None


async def test_delete_removes_topics_and_progress(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    repo = ProfileRepo(db, clock)
    await repo.create(learner.id, "Python", "Write small scripts", TOPICS)

    await repo.delete(learner.id)

    assert await repo.get(learner.id) is None
    async with db.transaction() as conn:
        topics = await (await conn.execute("SELECT COUNT(*) FROM topics")).fetchone()
        progress = await (await conn.execute("SELECT COUNT(*) FROM topic_progress")).fetchone()
    assert topics is not None and topics[0] == 0
    assert progress is not None and progress[0] == 0
