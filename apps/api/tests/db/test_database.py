from study_tutor.config import Settings
from study_tutor.db.database import Database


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
