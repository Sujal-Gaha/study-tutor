from conftest import FixedClock, make_learner

from study_tutor.config import Settings
from study_tutor.db.database import Database
from study_tutor.tutor.scheduling import MASTERY_THRESHOLD


async def test_creates_schema_and_enables_foreign_keys(db: Database) -> None:
    async with db.transaction() as conn:
        tables = {
            row[0] async for row in await conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        foreign_keys = await (await conn.execute("PRAGMA foreign_keys")).fetchone()

    assert {
        "learners",
        "profiles",
        "topics",
        "topic_progress",
        "misconceptions",
        "sessions",
        "attempts",
    } <= tables
    assert foreign_keys is not None and foreign_keys[0] == 1


async def test_data_survives_reopen(settings: Settings) -> None:
    first = await Database.open(settings.database_path)
    async with first.transaction() as conn:
        await conn.execute(
            "INSERT INTO learners (id, username, password_hash, created_at) VALUES ('L1', 'ada', 'h', 'now')"
        )
    await first.close()

    second = await Database.open(settings.database_path)
    async with second.transaction() as conn:
        row = await (await conn.execute("SELECT username FROM learners WHERE id = 'L1'")).fetchone()
    await second.close()

    assert row is not None and row[0] == "ada"


async def test_transaction_rolls_back_on_error(db: Database) -> None:
    try:
        async with db.transaction() as conn:
            await conn.execute(
                "INSERT INTO learners (id, username, password_hash, created_at) VALUES ('L1', 'ada', 'h', 'now')"
            )
            raise RuntimeError("boom")
    except RuntimeError:
        pass

    async with db.transaction() as conn:
        row = await (await conn.execute("SELECT COUNT(*) FROM learners")).fetchone()
    assert row is not None and row[0] == 0


async def test_opening_a_database_corrects_mastery_to_the_latest_score(
    settings: Settings, clock: FixedClock
) -> None:
    first = await Database.open(settings.database_path)
    learner = await make_learner(first, clock)
    topics = ["slipped", "steady", "reset", "borderline"]
    async with first.transaction() as conn:
        await conn.executemany(
            "INSERT INTO topics (id, learner_id, position, title, summary) VALUES (?, ?, ?, 't', 's')",
            [(topic, learner.id, index) for index, topic in enumerate(topics)],
        )
        # rows as written when mastery followed the best score
        await conn.executemany(
            "INSERT INTO topic_progress (learner_id, topic_id, attempts, last_score, best_score, mastered) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (learner.id, "slipped", 2, 0.5, 1.0, 1),
                (learner.id, "steady", 2, 0.9, 1.0, 1),
                (learner.id, "reset", 0, None, 1.0, 0),
                (learner.id, "borderline", 1, MASTERY_THRESHOLD, MASTERY_THRESHOLD, 0),
            ],
        )
    await first.close()

    for _ in range(2):  # reopening is idempotent
        reopened = await Database.open(settings.database_path)
        async with reopened.transaction() as conn:
            rows = await (await conn.execute("SELECT topic_id, mastered FROM topic_progress")).fetchall()
        await reopened.close()
        assert {row["topic_id"]: row["mastered"] for row in rows} == {
            "slipped": 0,
            "steady": 1,
            "reset": 0,
            "borderline": 1,
        }


async def _mastered_after_reopen(
    settings: Settings, clock: FixedClock, attempts: int, last_score: float | None, mastered: int
) -> int:
    first = await Database.open(settings.database_path)
    learner = await make_learner(first, clock)
    async with first.transaction() as conn:
        await conn.execute(
            "INSERT INTO topics (id, learner_id, position, title, summary) VALUES ('t', ?, 0, 't', 's')",
            (learner.id,),
        )
        await conn.execute(
            "INSERT INTO topic_progress (learner_id, topic_id, attempts, last_score, best_score, mastered) "
            "VALUES (?, 't', ?, ?, 1.0, ?)",
            (learner.id, attempts, last_score, mastered),
        )
    await first.close()

    reopened = await Database.open(settings.database_path)
    async with reopened.transaction() as conn:
        row = await (await conn.execute("SELECT mastered FROM topic_progress")).fetchone()
    await reopened.close()
    assert row is not None
    return int(row["mastered"])


async def test_opening_a_database_leaves_mastery_unchanged_when_attempts_have_no_last_score(
    settings: Settings, clock: FixedClock
) -> None:
    assert await _mastered_after_reopen(settings, clock, attempts=1, last_score=None, mastered=1) == 1


async def test_opening_a_database_leaves_mastery_unchanged_when_there_are_no_attempts(
    settings: Settings, clock: FixedClock
) -> None:
    assert await _mastered_after_reopen(settings, clock, attempts=0, last_score=0.2, mastered=1) == 1
