from __future__ import annotations

import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = API_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from reset_db import reset_database  # noqa: E402

from study_tutor.clock import utc_now  # noqa: E402
from study_tutor.db.database import Database  # noqa: E402
from study_tutor.db.learners import LearnerRepo  # noqa: E402


@pytest.mark.asyncio
async def test_reset_database(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = data_dir / "tutor.db"
    checkpoint_path = data_dir / "checkpoints.db"
    chroma_path = data_dir / "chroma"

    # Pre-create files
    db_path.write_text("dummy db content")
    checkpoint_path.write_text("dummy checkpoint content")
    chroma_path.mkdir()
    (chroma_path / "dummy.txt").write_text("dummy vector")

    assert db_path.exists()
    assert checkpoint_path.exists()
    assert chroma_path.exists()

    # Perform reset with seed=True
    await reset_database(
        data_dir=data_dir,
        db_path=db_path,
        checkpoint_path=checkpoint_path,
        chroma_path=chroma_path,
        seed=True,
    )

    # Checkpoint and chroma should have been cleared
    assert not checkpoint_path.exists()
    assert not chroma_path.exists()

    # tutor.db should exist as a valid SQLite db with seeded accounts
    assert db_path.exists()
    db = await Database.open(str(db_path))
    try:
        repo = LearnerRepo(db, utc_now)
        admin = await repo.get_by_username("admin")
        user = await repo.get_by_username("user")
        assert admin is not None
        assert user is not None
    finally:
        await db.close()
