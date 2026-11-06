from conftest import FixedClock, make_learner

from study_tutor.db.database import Database
from study_tutor.db.sessions import SessionRepo


async def test_create_get_and_finish(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    repo = SessionRepo(db, clock)

    session = await repo.create(learner.id)
    assert await repo.get_active(learner.id) == session

    clock.advance(minutes=5)
    await repo.mark_finished(learner.id, session.id)

    finished = await repo.get(learner.id, session.id)
    assert finished is not None and finished.status == "finished"
    assert finished.updated_at == "2026-11-06T09:05:00+00:00"
    assert await repo.get_active(learner.id) is None


async def test_sessions_are_isolated_per_learner(db: Database, clock: FixedClock) -> None:
    ada = await make_learner(db, clock, "ada")
    bob = await make_learner(db, clock, "bob")
    repo = SessionRepo(db, clock)
    session = await repo.create(ada.id)

    assert await repo.get(bob.id, session.id) is None
    await repo.mark_finished(bob.id, session.id)
    still_active = await repo.get(ada.id, session.id)
    assert still_active is not None and still_active.status == "active"


async def test_list_and_delete_all(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    repo = SessionRepo(db, clock)
    first = await repo.create(learner.id)
    await repo.mark_finished(learner.id, first.id)
    second = await repo.create(learner.id)

    assert sorted(await repo.list_ids(learner.id)) == sorted([first.id, second.id])

    await repo.delete_all(learner.id)
    assert await repo.list_ids(learner.id) == []
