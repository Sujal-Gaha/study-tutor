import pytest
from conftest import FixedClock

from study_tutor.db.database import Database
from study_tutor.db.learners import LearnerRepo
from study_tutor.errors import ConflictError


async def test_create_and_get(db: Database, clock: FixedClock) -> None:
    repo = LearnerRepo(db, clock)

    created = await repo.create("Ada", "hash")

    assert await repo.get(created.id) == created
    assert created.created_at == "2026-11-06T09:00:00+00:00"
    assert len(created.id) == 32


async def test_usernames_are_case_insensitive(db: Database, clock: FixedClock) -> None:
    repo = LearnerRepo(db, clock)
    created = await repo.create("Ada", "hash")

    assert await repo.get_by_username("ADA") == created
    with pytest.raises(ConflictError, match="already taken"):
        await repo.create("ada", "hash")


async def test_delete_cascades_to_profile(db: Database, clock: FixedClock) -> None:
    repo = LearnerRepo(db, clock)
    learner = await repo.create("ada", "hash")
    async with db.transaction() as conn:
        await conn.execute(
            "INSERT INTO profiles (learner_id, subject, goals, created_at) VALUES (?, 's', 'g', 'now')",
            (learner.id,),
        )

    await repo.delete(learner.id)

    assert await repo.get(learner.id) is None
    async with db.transaction() as conn:
        row = await (await conn.execute("SELECT COUNT(*) FROM profiles")).fetchone()
    assert row is not None and row[0] == 0
