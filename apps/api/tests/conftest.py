from pathlib import Path

import pytest
from pydantic import SecretStr

from study_tutor.config import Settings

TEST_SECRET = "test-secret-" + "x" * 32


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret=SecretStr(TEST_SECRET),
        database_path=str(tmp_path / "tutor.db"),
        checkpoint_path=str(tmp_path / "checkpoints.db"),
        chroma_path=str(tmp_path / "chroma"),
    )
