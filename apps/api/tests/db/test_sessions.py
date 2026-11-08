import asyncio
import sqlite3

import pytest
from conftest import FixedClock, make_learner

from study_tutor.config import Settings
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


async def test_get_or_create_active_is_atomic(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    repo = SessionRepo(db, clock)

    results = await asyncio.gather(*(repo.get_or_create_active(learner.id) for _ in range(5)))

    assert len({session.id for session, _ in results}) == 1
    assert sorted(created for _, created in results) == [False, False, False, False, True]
    assert len(await repo.list_ids(learner.id)) == 1


async def test_database_rejects_a_second_active_session(db: Database, clock: FixedClock) -> None:
    learner = await make_learner(db, clock)
    await SessionRepo(db, clock).create(learner.id)

    with pytest.raises(sqlite3.IntegrityError):
        async with db.transaction() as conn:
            await conn.execute(
                "INSERT INTO sessions (id, learner_id, status, created_at, updated_at) "
                "VALUES ('dup', ?, 'active', 'now', 'now')",
                (learner.id,),
            )


async def test_opening_a_database_with_duplicate_active_sessions_keeps_only_the_newest(
    settings: Settings, clock: FixedClock
) -> None:
    first = await Database.open(settings.database_path)
    learner = await make_learner(first, clock)
    other = await make_learner(first, clock, "bob")
    async with first.transaction() as conn:
        await conn.execute("DROP INDEX idx_sessions_one_active")  # databases from before the index
        await conn.executemany(
            "INSERT INTO sessions (id, learner_id, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            [
                ("old", learner.id, "active", "2026-11-01T09:00:00+00:00", "2026-11-01T09:00:00+00:00"),
                ("new", learner.id, "active", "2026-11-03T09:00:00+00:00", "2026-11-03T09:00:00+00:00"),
                ("mid", learner.id, "active", "2026-11-02T09:00:00+00:00", "2026-11-02T09:00:00+00:00"),
                ("solo", other.id, "active", "2026-11-01T09:00:00+00:00", "2026-11-01T09:00:00+00:00"),
            ],
        )
    await first.close()

    for _ in range(2):  # reopening is idempotent
        reopened = await Database.open(settings.database_path)
        async with reopened.transaction() as conn:
            rows = await (await conn.execute("SELECT id, status FROM sessions ORDER BY id")).fetchall()
        await reopened.close()
        assert {row["id"]: row["status"] for row in rows} == {
            "old": "finished",
            "mid": "finished",
            "new": "active",
            "solo": "active",
        }


async def test_duplicate_active_sessions_with_the_same_timestamp_keep_the_highest_rowid(
    settings: Settings, clock: FixedClock
) -> None:
    stamp = "2026-11-02T09:00:00+00:00"
    first = await Database.open(settings.database_path)
    learner = await make_learner(first, clock)
    async with first.transaction() as conn:
        await conn.execute("DROP INDEX idx_sessions_one_active")  # databases from before the index
        await conn.executemany(
            "INSERT INTO sessions (id, learner_id, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            [
                ("done-1", learner.id, "finished", "2026-10-01T09:00:00+00:00", "2026-10-01T10:00:00+00:00"),
                ("zzz-first", learner.id, "active", stamp, stamp),  # ids sort against insertion order
                ("done-2", learner.id, "finished", "2026-12-01T09:00:00+00:00", "2026-12-01T10:00:00+00:00"),
                ("aaa-second", learner.id, "active", stamp, stamp),
            ],
        )
    await first.close()

    for _ in range(2):  # reopening is idempotent
        reopened = await Database.open(settings.database_path)
        async with reopened.transaction() as conn:
            rows = await (await conn.execute("SELECT id, status, updated_at FROM sessions")).fetchall()
        await reopened.close()
        assert {row["id"]: (row["status"], row["updated_at"]) for row in rows} == {
            "done-1": ("finished", "2026-10-01T10:00:00+00:00"),
            "done-2": ("finished", "2026-12-01T10:00:00+00:00"),
            "zzz-first": ("finished", stamp),
            "aaa-second": ("active", stamp),
        }
