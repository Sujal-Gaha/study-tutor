# Phase 1 — Foundation (Tasks 1–6)

Read `00-index.md` first (Global Constraints apply to every task).

---

### Task 1: Baseline commit, settings, errors, clock, metrics

**Files:**
- Modify: `apps/api/pyproject.toml` (pytest options)
- Modify: `apps/api/src/study_tutor/config.py`
- Modify: `apps/api/src/study_tutor/main.py`
- Modify: `apps/api/src/study_tutor/openapi.py`
- Modify: `apps/api/.env.example`
- Modify: `Makefile` (`setup`, `dev-api`)
- Create: `apps/api/src/study_tutor/errors.py`
- Create: `apps/api/src/study_tutor/clock.py`
- Create: `apps/api/src/study_tutor/metrics.py`
- Create: `apps/api/src/study_tutor/logging_setup.py`
- Create: `apps/api/tests/conftest.py`
- Modify: `apps/api/tests/test_health.py`
- Test: `apps/api/tests/test_config.py`, `apps/api/tests/test_metrics.py`

**Interfaces:**
- Consumes: the existing skeleton (`create_app` in `main.py`).
- Produces:
  - `Settings` fields: `ollama_base_url: str`, `ollama_model: str`, `llm_timeout_seconds: float`, `llm_max_retries: int`, `database_path: str`, `checkpoint_path: str`, `jwt_secret: SecretStr`, `jwt_ttl_minutes: int`, `cookie_secure: bool`, `cors_origins: list[str]`, `max_topics_per_session: int`, `embedding_model: str`, `chroma_path: str`, `max_upload_mb: int`; `get_settings() -> Settings`.
  - `errors.AppError(detail: str)` with class attrs `status_code: int`, `code: str`; subclasses `AuthError` (401, `unauthorized`), `NotFoundError` (404, `not_found`), `ConflictError` (409, `conflict`), `InvalidInputError` (422, `invalid_input`), `LLMOutputError` (502, `llm_invalid_output`), `LLMUnavailableError` (503, `llm_unavailable`).
  - `clock.Clock = Callable[[], datetime]`, `utc_now() -> datetime`, `to_iso(datetime) -> str`, `from_iso(str) -> datetime`.
  - `metrics.RunMetrics` (mutable dataclass: `operation`, `ids`, `llm_calls`, `llm_retries`, `llm_failures`, `outcome: str = "ok"`), `metrics.track(operation: str, **ids: str) -> AsyncContextManager[RunMetrics]` (on exception sets `outcome` to the error `code`), `metrics.record_llm_call(*, retries: int = 0, failed: bool = False) -> None`.
  - `logging_setup.configure_logging(level: str = "INFO") -> None`.
  - Test fixtures: `settings` (temp paths), `TEST_SECRET`.

- [ ] **Step 1: Commit the skeleton and branch**

```bash
cd /home/sujal/programming/personal/study-tutor
git add -A
git commit -m "chore: scaffold pnpm + uv monorepo with FastAPI and React apps"
git checkout -b feat/study-tutor
```

- [ ] **Step 2: Configure pytest import mode and ruff**

In `apps/api/pyproject.toml`, replace the `[tool.pytest.ini_options]`, `[tool.ruff]` and `[tool.ruff.lint]` tables with:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["tests"]
addopts = "--import-mode=importlib"
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"

[tool.ruff]
line-length = 110
target-version = "py313"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM", "ASYNC"]
# The formatter owns line length; long SQL strings and assertions are allowed.
ignore = ["E501"]
```

- [ ] **Step 3: Write the failing tests**

`apps/api/tests/conftest.py`:

```python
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
```

`apps/api/tests/test_config.py`:

```python
import pytest
from pydantic import SecretStr, ValidationError

from study_tutor.config import Settings


def test_requires_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TUTOR_JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(_env_file=None)


def test_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(_env_file=None, jwt_secret=SecretStr("short"))


def test_reads_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TUTOR_JWT_SECRET", "s" * 32)
    monkeypatch.setenv("TUTOR_OLLAMA_MODEL", "llama3.2")
    monkeypatch.setenv("TUTOR_LLM_MAX_RETRIES", "4")

    settings = Settings(_env_file=None)

    assert settings.ollama_model == "llama3.2"
    assert settings.llm_max_retries == 4


def test_secret_is_not_in_repr() -> None:
    settings = Settings(_env_file=None, jwt_secret=SecretStr("s" * 40))
    assert "s" * 40 not in repr(settings)
```

`apps/api/tests/test_metrics.py`:

```python
import json
import logging
from unittest.mock import ANY

import pytest

from study_tutor.errors import LLMOutputError
from study_tutor.metrics import record_llm_call, track


async def test_track_logs_counts_and_ids(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")

    async with track("draft_syllabus", learner_id="L1"):
        record_llm_call(retries=2)
        record_llm_call(failed=True)

    payload = json.loads(caplog.records[-1].getMessage())
    assert payload == {
        "operation": "draft_syllabus",
        "learner_id": "L1",
        "outcome": "ok",
        "latency_ms": ANY,
        "llm_calls": 2,
        "llm_retries": 2,
        "llm_failures": 1,
    }


async def test_track_records_error_code(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")

    with pytest.raises(LLMOutputError):
        async with track("draft_quiz"):
            raise LLMOutputError("bad output")

    assert json.loads(caplog.records[-1].getMessage())["outcome"] == "llm_invalid_output"


def test_record_without_tracking_is_a_no_op(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.metrics")
    record_llm_call(retries=1)
    assert caplog.records == []
```

Replace `apps/api/tests/test_health.py`:

```python
from fastapi.testclient import TestClient

from study_tutor.config import Settings
from study_tutor.main import create_app


def test_health_reports_ok_and_configured_model(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model": settings.ollama_model}
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest -v`
Expected: FAIL. `ModuleNotFoundError: No module named 'study_tutor.errors'`, plus `Settings` rejecting `jwt_secret`.

- [ ] **Step 5: Implement**

`apps/api/src/study_tutor/config.py`:

```python
from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables prefixed with TUTOR_."""

    model_config = SettingsConfigDict(env_prefix="TUTOR_", env_file=".env", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    database_path: str = "data/tutor.db"
    checkpoint_path: str = "data/checkpoints.db"

    jwt_secret: SecretStr
    jwt_ttl_minutes: int = Field(default=60 * 24 * 7, gt=0)
    cookie_secure: bool = False

    cors_origins: list[str] = ["http://localhost:5173"]
    max_topics_per_session: int = Field(default=3, ge=1, le=10)

    embedding_model: str = "nomic-embed-text"
    chroma_path: str = "data/chroma"
    max_upload_mb: int = Field(default=5, ge=1, le=50)

    @field_validator("jwt_secret")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("TUTOR_JWT_SECRET must be at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # jwt_secret comes from the environment / .env
```

`apps/api/src/study_tutor/errors.py`:

```python
from typing import ClassVar


class AppError(Exception):
    """An error with a user-facing message and a stable machine-readable code."""

    status_code: ClassVar[int] = 500
    code: ClassVar[str] = "internal_error"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class AuthError(AppError):
    status_code = 401
    code = "unauthorized"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class InvalidInputError(AppError):
    status_code = 422
    code = "invalid_input"


class LLMOutputError(AppError):
    status_code = 502
    code = "llm_invalid_output"


class LLMUnavailableError(AppError):
    status_code = 503
    code = "llm_unavailable"
```

`apps/api/src/study_tutor/clock.py`:

```python
from collections.abc import Callable
from datetime import UTC, datetime

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def from_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)
```

`apps/api/src/study_tutor/metrics.py`:

```python
"""Per-operation execution metrics. Logs ids and counts only, never content."""

import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

logger = logging.getLogger("study_tutor.metrics")


@dataclass
class RunMetrics:
    operation: str
    ids: dict[str, str]
    llm_calls: int = 0
    llm_retries: int = 0
    llm_failures: int = 0
    # Callers that turn an exception into a response (e.g. an SSE error event) set this themselves.
    outcome: str = "ok"
    started: float = field(default_factory=time.perf_counter)


_current: ContextVar[RunMetrics | None] = ContextVar("run_metrics", default=None)


def record_llm_call(*, retries: int = 0, failed: bool = False) -> None:
    metrics = _current.get()
    if metrics is None:
        return
    metrics.llm_calls += 1
    metrics.llm_retries += retries
    if failed:
        metrics.llm_failures += 1


@asynccontextmanager
async def track(operation: str, **ids: str) -> AsyncIterator[RunMetrics]:
    metrics = RunMetrics(operation=operation, ids=ids)
    token = _current.set(metrics)
    try:
        yield metrics
    except Exception as exc:
        metrics.outcome = str(getattr(exc, "code", type(exc).__name__))
        raise
    finally:
        # Streaming responses can finish in a different context; the metrics are still logged.
        with contextlib.suppress(ValueError):
            _current.reset(token)
        logger.info(
            json.dumps(
                {
                    "operation": operation,
                    **ids,
                    "outcome": metrics.outcome,
                    "latency_ms": round((time.perf_counter() - metrics.started) * 1000, 1),
                    "llm_calls": metrics.llm_calls,
                    "llm_retries": metrics.llm_retries,
                    "llm_failures": metrics.llm_failures,
                }
            )
        )
```

`apps/api/src/study_tutor/logging_setup.py`:

```python
import logging


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # aiosqlite logs every statement with its parameters at DEBUG, which would leak learner content.
    logging.getLogger("aiosqlite").setLevel(logging.INFO)
```

`apps/api/src/study_tutor/main.py` (the app is now built by a factory, so importing the module never needs secrets):

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from study_tutor.config import Settings, get_settings


class HealthResponse(BaseModel):
    status: str
    model: str


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Study Tutor API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthResponse, operation_id="getHealth")
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", model=settings.ollama_model)

    return app


def run() -> None:
    import uvicorn

    uvicorn.run(
        "study_tutor.main:create_app", factory=True, host="127.0.0.1", port=8000, reload=True
    )
```

`apps/api/src/study_tutor/openapi.py`:

```python
"""Print the API's OpenAPI schema as JSON. Used by `make api-types`."""

import json
from typing import Any

from pydantic import SecretStr

from study_tutor.config import Settings
from study_tutor.main import create_app


def build_schema() -> dict[str, Any]:
    settings = Settings(_env_file=None, jwt_secret=SecretStr("openapi-generation-placeholder-0000"))
    return create_app(settings).openapi()


if __name__ == "__main__":
    print(json.dumps(build_schema(), indent=2))
```

Append to `apps/api/.env.example`:

```dotenv

# Auth. `make setup` appends a random TUTOR_JWT_SECRET (>= 32 chars) to apps/api/.env.
# TUTOR_JWT_SECRET=
TUTOR_JWT_TTL_MINUTES=10080
TUTOR_COOKIE_SECURE=false

# Tutoring
TUTOR_MAX_TOPICS_PER_SESSION=3

# Document-grounded material (Part 2)
TUTOR_EMBEDDING_MODEL=nomic-embed-text
TUTOR_CHROMA_PATH=data/chroma
TUTOR_MAX_UPLOAD_MB=5
```

In the root `Makefile`, replace the `setup` and `dev-api` recipes:

```make
setup:
	cd $(API_DIR) && uv sync
	pnpm install
	@test -f $(API_DIR)/.env || cp $(API_DIR)/.env.example $(API_DIR)/.env
	@grep -q '^TUTOR_JWT_SECRET=' $(API_DIR)/.env || \
		echo "TUTOR_JWT_SECRET=$$(cd $(API_DIR) && uv run python -c 'import secrets; print(secrets.token_urlsafe(48))')" >> $(API_DIR)/.env

dev-api:
	cd $(API_DIR) && uv run uvicorn study_tutor.main:create_app --factory --reload --host 127.0.0.1 --port $(API_PORT)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest -v && uv run mypy src && uv run ruff check . && uv run ruff format --check .`
Expected: all tests PASS, and mypy, ruff check and ruff format are clean.

- [ ] **Step 7: Commit**

```bash
git add Makefile apps/api/pyproject.toml apps/api/.env.example apps/api/src/study_tutor apps/api/tests
git commit -m "feat(api): settings, error hierarchy, clock and metrics"
```

---

### Task 2: Database and learner repository

**Files:**
- Create: `apps/api/src/study_tutor/db/__init__.py` (empty)
- Create: `apps/api/src/study_tutor/db/schema.py`
- Create: `apps/api/src/study_tutor/db/database.py`
- Create: `apps/api/src/study_tutor/db/learners.py`
- Modify: `apps/api/tests/conftest.py` (add `FixedClock`, `clock`, `db`, `make_learner`)
- Test: `apps/api/tests/db/test_database.py`, `apps/api/tests/db/test_learners.py`

**Interfaces:**
- Consumes: `Clock`, `to_iso`, `ConflictError`, `settings` fixture.
- Produces:
  - `Database.open(path: str) -> Database` (async classmethod), `Database.transaction() -> AsyncContextManager[aiosqlite.Connection]`, `Database.close() -> None`.
  - `Learner(id: str, username: str, password_hash: str, created_at: str)` (frozen dataclass).
  - `LearnerRepo(db: Database, clock: Clock)` with `create(username, password_hash) -> Learner`, `get(learner_id) -> Learner | None`, `get_by_username(username) -> Learner | None`, `delete(learner_id) -> None`.
  - Fixtures: `clock` (`FixedClock`, starts at `2026-11-06T09:00:00+00:00`, `.advance(**timedelta_kwargs)`), `db` (open `Database`), `make_learner(db, clock, username) -> Learner` (async helper).
- **Rule:** repository methods never call other repository methods inside `transaction()`, because the lock is not re-entrant.

- [ ] **Step 1: Write the failing tests**

Add to `apps/api/tests/conftest.py`:

```python
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from study_tutor.db.database import Database
from study_tutor.db.learners import Learner, LearnerRepo


class FixedClock:
    def __init__(self, start: datetime = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
async def db(settings: Settings) -> AsyncIterator[Database]:
    database = await Database.open(settings.database_path)
    yield database
    await database.close()


async def make_learner(db: Database, clock: FixedClock, username: str = "ada") -> Learner:
    return await LearnerRepo(db, clock).create(username, "hash-not-checked-here")
```

`apps/api/tests/db/test_database.py`:

```python
from study_tutor.config import Settings
from study_tutor.db.database import Database


async def test_creates_schema_and_enables_foreign_keys(db: Database) -> None:
    async with db.transaction() as conn:
        tables = {row[0] async for row in await conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        foreign_keys = await (await conn.execute("PRAGMA foreign_keys")).fetchone()

    assert {"learners", "profiles", "topics", "topic_progress", "misconceptions", "sessions", "attempts"} <= tables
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
```

`apps/api/tests/db/test_learners.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/db -v`
Expected: FAIL. `ModuleNotFoundError: No module named 'study_tutor.db'`.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/db/schema.py`:

```python
SCHEMA = """
CREATE TABLE IF NOT EXISTS learners (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    learner_id TEXT PRIMARY KEY REFERENCES learners(id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    goals TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topics (
    id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    UNIQUE (learner_id, position)
);

CREATE TABLE IF NOT EXISTS topic_progress (
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_score REAL,
    best_score REAL,
    mastered INTEGER NOT NULL DEFAULT 0,
    easiness REAL NOT NULL DEFAULT 2.5,
    repetitions INTEGER NOT NULL DEFAULT 0,
    interval_days INTEGER NOT NULL DEFAULT 0,
    due_at TEXT,
    last_studied_at TEXT,
    PRIMARY KEY (learner_id, topic_id)
);

CREATE TABLE IF NOT EXISTS misconceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('active', 'finished')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    question_index INTEGER NOT NULL,
    question_kind TEXT NOT NULL CHECK (question_kind IN ('mcq', 'short')),
    score REAL NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (session_id, topic_id, question_index)
);

CREATE INDEX IF NOT EXISTS idx_misconceptions_topic ON misconceptions (learner_id, topic_id);
CREATE INDEX IF NOT EXISTS idx_sessions_learner ON sessions (learner_id, status);
"""
```

`apps/api/src/study_tutor/db/database.py`:

```python
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Self

import aiosqlite

from study_tutor.db.schema import SCHEMA


class Database:
    """One shared SQLite connection. All access is serialised through `transaction()`."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn
        self._lock = asyncio.Lock()

    @classmethod
    async def open(cls, path: str) -> Self:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON")
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.executescript(SCHEMA)
        await conn.commit()
        return cls(conn)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        async with self._lock:
            try:
                yield self._conn
            except BaseException:
                await self._conn.rollback()
                raise
            else:
                await self._conn.commit()

    async def close(self) -> None:
        await self._conn.close()
```

`apps/api/src/study_tutor/db/learners.py`:

```python
from dataclasses import dataclass
from uuid import uuid4

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database
from study_tutor.errors import ConflictError


@dataclass(frozen=True)
class Learner:
    id: str
    username: str
    password_hash: str
    created_at: str


def _to_learner(row: aiosqlite.Row) -> Learner:
    return Learner(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        created_at=row["created_at"],
    )


class LearnerRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(self, username: str, password_hash: str) -> Learner:
        learner = Learner(
            id=uuid4().hex,
            username=username,
            password_hash=password_hash,
            created_at=to_iso(self._clock()),
        )
        async with self._db.transaction() as conn:
            try:
                await conn.execute(
                    "INSERT INTO learners (id, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
                    (learner.id, learner.username, learner.password_hash, learner.created_at),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError("That username is already taken.") from exc
        return learner

    async def get(self, learner_id: str) -> Learner | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM learners WHERE id = ?", (learner_id,))
            row = await cursor.fetchone()
        return _to_learner(row) if row else None

    async def get_by_username(self, username: str) -> Learner | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM learners WHERE username = ?", (username,))
            row = await cursor.fetchone()
        return _to_learner(row) if row else None

    async def delete(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM learners WHERE id = ?", (learner_id,))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/db -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/db apps/api/tests/conftest.py apps/api/tests/db
git commit -m "feat(api): sqlite database and learner repository"
```

---

### Task 3: Profile and session repositories

**Files:**
- Create: `apps/api/src/study_tutor/db/profiles.py`
- Create: `apps/api/src/study_tutor/db/sessions.py`
- Test: `apps/api/tests/db/test_profiles.py`, `apps/api/tests/db/test_sessions.py`

**Interfaces:**
- Consumes: `Database`, `Clock`, `to_iso`, `ConflictError`, fixtures `db`, `clock`, `make_learner`.
- Produces:
  - `Topic(id: str, position: int, title: str, summary: str)`; `Profile(learner_id: str, subject: str, goals: str, created_at: str, topics: tuple[Topic, ...])`.
  - `ProfileRepo(db, clock)`: `create(learner_id, subject, goals, topics: Sequence[tuple[str, str]]) -> Profile` (tuples are `(title, summary)`; also inserts a default `topic_progress` row per topic; raises `ConflictError` if a profile exists), `get(learner_id) -> Profile | None`, `delete(learner_id) -> None` (removes profile, topics and, by cascade, progress, misconceptions and attempts).
  - `StudySession(id: str, learner_id: str, status: Literal["active", "finished"], created_at: str, updated_at: str)`.
  - `SessionRepo(db, clock)`: `create(learner_id) -> StudySession`, `get(learner_id, session_id) -> StudySession | None`, `get_active(learner_id) -> StudySession | None`, `mark_finished(learner_id, session_id) -> None`, `list_ids(learner_id) -> list[str]`, `delete_all(learner_id) -> None`.

- [ ] **Step 1: Write the failing tests**

`apps/api/tests/db/test_profiles.py`:

```python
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
        row = await (await conn.execute(
            "SELECT COUNT(*), SUM(attempts) FROM topic_progress WHERE learner_id = ?", (learner.id,)
        )).fetchone()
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
```

`apps/api/tests/db/test_sessions.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/db/test_profiles.py tests/db/test_sessions.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/db/profiles.py`:

```python
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import uuid4

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database
from study_tutor.errors import ConflictError


@dataclass(frozen=True)
class Topic:
    id: str
    position: int
    title: str
    summary: str


@dataclass(frozen=True)
class Profile:
    learner_id: str
    subject: str
    goals: str
    created_at: str
    topics: tuple[Topic, ...]


class ProfileRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(
        self, learner_id: str, subject: str, goals: str, topics: Sequence[tuple[str, str]]
    ) -> Profile:
        created_at = to_iso(self._clock())
        new_topics = tuple(
            Topic(id=uuid4().hex, position=position, title=title, summary=summary)
            for position, (title, summary) in enumerate(topics)
        )
        async with self._db.transaction() as conn:
            try:
                await conn.execute(
                    "INSERT INTO profiles (learner_id, subject, goals, created_at) VALUES (?, ?, ?, ?)",
                    (learner_id, subject, goals, created_at),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError(
                    "You already have a study profile. Start over from Settings to change subject."
                ) from exc
            await conn.executemany(
                "INSERT INTO topics (id, learner_id, position, title, summary) VALUES (?, ?, ?, ?, ?)",
                [(t.id, learner_id, t.position, t.title, t.summary) for t in new_topics],
            )
            await conn.executemany(
                "INSERT INTO topic_progress (learner_id, topic_id) VALUES (?, ?)",
                [(learner_id, t.id) for t in new_topics],
            )
        return Profile(learner_id, subject, goals, created_at, new_topics)

    async def get(self, learner_id: str) -> Profile | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM profiles WHERE learner_id = ?", (learner_id,))
            row = await cursor.fetchone()
            if row is None:
                return None
            cursor = await conn.execute(
                "SELECT id, position, title, summary FROM topics WHERE learner_id = ? ORDER BY position",
                (learner_id,),
            )
            topic_rows = await cursor.fetchall()
        return Profile(
            learner_id=row["learner_id"],
            subject=row["subject"],
            goals=row["goals"],
            created_at=row["created_at"],
            topics=tuple(
                Topic(id=r["id"], position=r["position"], title=r["title"], summary=r["summary"])
                for r in topic_rows
            ),
        )

    async def delete(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM topics WHERE learner_id = ?", (learner_id,))
            await conn.execute("DELETE FROM profiles WHERE learner_id = ?", (learner_id,))
```

`apps/api/src/study_tutor/db/sessions.py`:

```python
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database

SessionStatus = Literal["active", "finished"]


@dataclass(frozen=True)
class StudySession:
    id: str
    learner_id: str
    status: SessionStatus
    created_at: str
    updated_at: str


def _to_session(row: aiosqlite.Row) -> StudySession:
    return StudySession(
        id=row["id"],
        learner_id=row["learner_id"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SessionRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(self, learner_id: str) -> StudySession:
        now = to_iso(self._clock())
        session = StudySession(uuid4().hex, learner_id, "active", now, now)
        async with self._db.transaction() as conn:
            await conn.execute(
                "INSERT INTO sessions (id, learner_id, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (session.id, learner_id, session.status, now, now),
            )
        return session

    async def get(self, learner_id: str, session_id: str) -> StudySession | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM sessions WHERE learner_id = ? AND id = ?", (learner_id, session_id)
            )
            row = await cursor.fetchone()
        return _to_session(row) if row else None

    async def get_active(self, learner_id: str) -> StudySession | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM sessions WHERE learner_id = ? AND status = 'active' "
                "ORDER BY created_at DESC LIMIT 1",
                (learner_id,),
            )
            row = await cursor.fetchone()
        return _to_session(row) if row else None

    async def mark_finished(self, learner_id: str, session_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute(
                "UPDATE sessions SET status = 'finished', updated_at = ? WHERE learner_id = ? AND id = ?",
                (to_iso(self._clock()), learner_id, session_id),
            )

    async def list_ids(self, learner_id: str) -> list[str]:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT id FROM sessions WHERE learner_id = ?", (learner_id,))
            rows = await cursor.fetchall()
        return [row["id"] for row in rows]

    async def delete_all(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM sessions WHERE learner_id = ?", (learner_id,))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/db -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/db apps/api/tests/db
git commit -m "feat(api): profile and session repositories"
```

---

### Task 4: SM-2 scheduling and progress repository

**Files:**
- Create: `apps/api/src/study_tutor/tutor/__init__.py` (empty)
- Create: `apps/api/src/study_tutor/tutor/scheduling.py`
- Create: `apps/api/src/study_tutor/db/progress.py`
- Test: `apps/api/tests/tutor/test_scheduling.py`, `apps/api/tests/db/test_progress.py`

**Interfaces:**
- Consumes: `Database`, `Clock`, `to_iso`, `NotFoundError`, `ProfileRepo` (tests only), fixtures.
- Produces:
  - `scheduling.MASTERY_THRESHOLD = 0.8`, `ReviewState(easiness: float = 2.5, repetitions: int = 0, interval_days: int = 0)`, `quality_from_score(score: float) -> int`, `next_review(state: ReviewState, score: float) -> ReviewState`.
  - `progress.QuestionScore(question_index: int, kind: Literal["mcq", "short"], score: float)`.
  - `progress.TopicResult(session_id: str, topic_id: str, scores: tuple[QuestionScore, ...], misconceptions: tuple[str, ...])` with property `score -> float` (the mean).
  - `progress.TopicProgress(topic_id, position, title, summary, attempts: int, last_score: float | None, best_score: float | None, mastered: bool, review: ReviewState, due_at: str | None, last_studied_at: str | None, misconceptions: tuple[str, ...])`.
  - `ProgressRepo(db, clock)`: `list_topics(learner_id) -> list[TopicProgress]` (by position), `get_topic(learner_id, topic_id) -> TopicProgress | None`, `record_topic_result(learner_id, result: TopicResult) -> TopicProgress | None` (returns `None` if this session already recorded this topic), `reset(learner_id) -> None`.
  - Misconception rules: a result with score ≥ `MASTERY_THRESHOLD` first deletes the topic's earlier misconceptions; then the result's misconceptions are inserted (deduplicated against existing rows). `misconceptions` lists the 5 most recent, newest first.

- [ ] **Step 1: Write the failing tests**

`apps/api/tests/tutor/test_scheduling.py`:

```python
import pytest

from study_tutor.tutor.scheduling import ReviewState, next_review, quality_from_score


@pytest.mark.parametrize(
    ("score", "quality"), [(0.0, 0), (0.33, 2), (0.67, 3), (1.0, 5), (-1.0, 0), (2.0, 5)]
)
def test_quality_from_score(score: float, quality: int) -> None:
    assert quality_from_score(score) == quality


def test_perfect_scores_grow_the_interval() -> None:
    first = next_review(ReviewState(), 1.0)
    second = next_review(first, 1.0)
    third = next_review(second, 1.0)

    assert (first.repetitions, first.interval_days) == (1, 1)
    assert (second.repetitions, second.interval_days) == (2, 6)
    assert third.repetitions == 3
    assert third.interval_days == 17  # round(6 * 2.8)
    assert third.easiness == pytest.approx(2.8)


def test_failure_resets_repetitions_and_lowers_easiness() -> None:
    state = next_review(ReviewState(easiness=2.5, repetitions=3, interval_days=17), 0.0)

    assert (state.repetitions, state.interval_days) == (0, 1)
    assert state.easiness == pytest.approx(1.7)


def test_easiness_never_drops_below_minimum() -> None:
    state = ReviewState(easiness=1.3)
    assert next_review(state, 0.0).easiness == pytest.approx(1.3)


def test_borderline_pass_counts_as_a_repetition() -> None:
    state = next_review(ReviewState(), 0.67)
    assert (state.repetitions, state.interval_days) == (1, 1)
    assert state.easiness == pytest.approx(2.36)
```

`apps/api/tests/db/test_progress.py`:

```python
import pytest
from conftest import FixedClock, make_learner

from study_tutor.db.database import Database
from study_tutor.db.profiles import Profile, ProfileRepo
from study_tutor.db.progress import ProgressRepo, QuestionScore, TopicResult
from study_tutor.errors import NotFoundError

TOPICS = [("Variables", "Naming and storing values."), ("Loops", "Repeating work with for and while.")]


async def _profile(db: Database, clock: FixedClock, username: str = "ada") -> Profile:
    learner = await make_learner(db, clock, username)
    return await ProfileRepo(db, clock).create(learner.id, "Python", "Write small scripts", TOPICS)


def _result(topic_id: str, session_id: str = "S1", scores: tuple[float, ...] = (1.0, 1.0, 0.0),
            misconceptions: tuple[str, ...] = ("Thinks = compares values",)) -> TopicResult:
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


async def test_misconceptions_are_deduplicated_and_capped(db: Database, clock: FixedClock) -> None:
    profile = await _profile(db, clock)
    repo = ProgressRepo(db, clock)
    topic_id = profile.topics[0].id
    for session in range(4):
        await repo.record_topic_result(
            profile.learner_id,
            _result(topic_id, f"S{session}", scores=(0.0, 0.0, 0.0),
                    misconceptions=(f"m{session}a", f"m{session}b", "repeat")),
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/tutor/test_scheduling.py tests/db/test_progress.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/tutor/scheduling.py`:

```python
"""SM-2 spaced repetition, applied per topic."""

from dataclasses import dataclass

MASTERY_THRESHOLD = 0.8
MIN_EASINESS = 1.3


@dataclass(frozen=True)
class ReviewState:
    easiness: float = 2.5
    repetitions: int = 0
    interval_days: int = 0


def quality_from_score(score: float) -> int:
    return round(min(max(score, 0.0), 1.0) * 5)


def next_review(state: ReviewState, score: float) -> ReviewState:
    quality = quality_from_score(score)
    lapse = 5 - quality
    easiness = max(MIN_EASINESS, state.easiness + 0.1 - lapse * (0.08 + lapse * 0.02))
    if quality < 3:
        return ReviewState(easiness=easiness, repetitions=0, interval_days=1)
    repetitions = state.repetitions + 1
    if repetitions == 1:
        interval = 1
    elif repetitions == 2:
        interval = 6
    else:
        interval = round(state.interval_days * easiness)
    return ReviewState(easiness=easiness, repetitions=repetitions, interval_days=interval)
```

`apps/api/src/study_tutor/db/progress.py`:

```python
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database
from study_tutor.errors import NotFoundError
from study_tutor.tutor.scheduling import MASTERY_THRESHOLD, ReviewState, next_review

MAX_MISCONCEPTIONS = 5


@dataclass(frozen=True)
class QuestionScore:
    question_index: int
    kind: Literal["mcq", "short"]
    score: float


@dataclass(frozen=True)
class TopicResult:
    session_id: str
    topic_id: str
    scores: tuple[QuestionScore, ...]
    misconceptions: tuple[str, ...]

    @property
    def score(self) -> float:
        return sum(s.score for s in self.scores) / len(self.scores) if self.scores else 0.0


@dataclass(frozen=True)
class TopicProgress:
    topic_id: str
    position: int
    title: str
    summary: str
    attempts: int
    last_score: float | None
    best_score: float | None
    mastered: bool
    review: ReviewState
    due_at: str | None
    last_studied_at: str | None
    misconceptions: tuple[str, ...]


_SELECT_TOPICS = """
SELECT t.id, t.position, t.title, t.summary, p.attempts, p.last_score, p.best_score, p.mastered,
       p.easiness, p.repetitions, p.interval_days, p.due_at, p.last_studied_at
FROM topics t
JOIN topic_progress p ON p.topic_id = t.id AND p.learner_id = t.learner_id
WHERE t.learner_id = ?
"""


async def _select_topics(
    conn: aiosqlite.Connection, learner_id: str, topic_id: str | None = None
) -> list[TopicProgress]:
    sql = _SELECT_TOPICS + (" AND t.id = ?" if topic_id else "") + " ORDER BY t.position"
    params: tuple[str, ...] = (learner_id, topic_id) if topic_id else (learner_id,)
    rows = await (await conn.execute(sql, params)).fetchall()
    found: dict[str, list[str]] = defaultdict(list)
    cursor = await conn.execute(
        "SELECT topic_id, description FROM misconceptions WHERE learner_id = ? ORDER BY id DESC",
        (learner_id,),
    )
    for row in await cursor.fetchall():
        if len(found[row["topic_id"]]) < MAX_MISCONCEPTIONS:
            found[row["topic_id"]].append(row["description"])
    return [
        TopicProgress(
            topic_id=row["id"],
            position=row["position"],
            title=row["title"],
            summary=row["summary"],
            attempts=row["attempts"],
            last_score=row["last_score"],
            best_score=row["best_score"],
            mastered=bool(row["mastered"]),
            review=ReviewState(row["easiness"], row["repetitions"], row["interval_days"]),
            due_at=row["due_at"],
            last_studied_at=row["last_studied_at"],
            misconceptions=tuple(found[row["id"]]),
        )
        for row in rows
    ]


class ProgressRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def list_topics(self, learner_id: str) -> list[TopicProgress]:
        async with self._db.transaction() as conn:
            return await _select_topics(conn, learner_id)

    async def get_topic(self, learner_id: str, topic_id: str) -> TopicProgress | None:
        async with self._db.transaction() as conn:
            found = await _select_topics(conn, learner_id, topic_id)
        return found[0] if found else None

    async def record_topic_result(self, learner_id: str, result: TopicResult) -> TopicProgress | None:
        if not result.scores:
            raise ValueError("A topic result needs at least one question score")
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT 1 FROM attempts WHERE learner_id = ? AND session_id = ? AND topic_id = ? LIMIT 1",
                (learner_id, result.session_id, result.topic_id),
            )
            if await cursor.fetchone():
                return None
            current = await _select_topics(conn, learner_id, result.topic_id)
            if not current:
                raise NotFoundError("That topic no longer exists in your syllabus.")
            topic = current[0]
            now = self._clock()
            score = result.score
            review = next_review(topic.review, score)
            best = score if topic.best_score is None else max(score, topic.best_score)
            await conn.execute(
                """UPDATE topic_progress
                   SET attempts = attempts + 1, last_score = ?, best_score = ?, mastered = ?,
                       easiness = ?, repetitions = ?, interval_days = ?, due_at = ?, last_studied_at = ?
                   WHERE learner_id = ? AND topic_id = ?""",
                (
                    score,
                    best,
                    int(best >= MASTERY_THRESHOLD),
                    review.easiness,
                    review.repetitions,
                    review.interval_days,
                    to_iso(now + timedelta(days=review.interval_days)),
                    to_iso(now),
                    learner_id,
                    result.topic_id,
                ),
            )
            await conn.executemany(
                """INSERT INTO attempts
                   (learner_id, session_id, topic_id, question_index, question_kind, score, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (learner_id, result.session_id, result.topic_id, s.question_index, s.kind, s.score, to_iso(now))
                    for s in result.scores
                ],
            )
            if score >= MASTERY_THRESHOLD:
                await conn.execute(
                    "DELETE FROM misconceptions WHERE learner_id = ? AND topic_id = ?",
                    (learner_id, result.topic_id),
                )
            for description in dict.fromkeys(result.misconceptions):
                await conn.execute(
                    """INSERT INTO misconceptions (learner_id, topic_id, description, created_at)
                       SELECT ?, ?, ?, ?
                       WHERE NOT EXISTS (
                           SELECT 1 FROM misconceptions
                           WHERE learner_id = ? AND topic_id = ? AND description = ?)""",
                    (learner_id, result.topic_id, description, to_iso(now),
                     learner_id, result.topic_id, description),
                )
            updated = await _select_topics(conn, learner_id, result.topic_id)
        return updated[0]

    async def reset(self, learner_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute("DELETE FROM attempts WHERE learner_id = ?", (learner_id,))
            await conn.execute("DELETE FROM misconceptions WHERE learner_id = ?", (learner_id,))
            await conn.execute(
                """UPDATE topic_progress
                   SET attempts = 0, last_score = NULL, best_score = NULL, mastered = 0,
                       easiness = 2.5, repetitions = 0, interval_days = 0, due_at = NULL,
                       last_studied_at = NULL
                   WHERE learner_id = ?""",
                (learner_id,),
            )
```

Note on `test_misconceptions_are_deduplicated_and_capped`: `"repeat"` is inserted once (in session 0) and never again, so the five newest rows are `m3b, m3a, m2b, m2a, m1b`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/tutor tests/db -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/tutor apps/api/src/study_tutor/db/progress.py apps/api/tests/tutor apps/api/tests/db/test_progress.py
git commit -m "feat(api): SM-2 scheduling and progress repository"
```

---

### Task 5: Password hashing and session tokens

**Files:**
- Modify: `apps/api/pyproject.toml` (via `uv add bcrypt pyjwt`)
- Create: `apps/api/src/study_tutor/auth/__init__.py` (empty)
- Create: `apps/api/src/study_tutor/auth/passwords.py`
- Create: `apps/api/src/study_tutor/auth/tokens.py`
- Test: `apps/api/tests/auth/test_passwords.py`, `apps/api/tests/auth/test_tokens.py`

**Interfaces:**
- Consumes: `AuthError`.
- Produces: `hash_password(password: str) -> str`, `verify_password(password: str, password_hash: str) -> bool`, `dummy_hash() -> str` (cached, for constant-time login on unknown users), `create_access_token(learner_id: str, secret: str, ttl: timedelta, now: datetime) -> str`, `decode_access_token(token: str, secret: str, now: datetime) -> str` (returns the learner id; raises `AuthError("Your session has expired. Please log in again.")`).
- Expiry is checked against the injected `now`, not the wall clock. Tests use a fixed clock, so PyJWT's built-in `exp` check would make them fail once the real date passes the token TTL.

- [ ] **Step 1: Add dependencies**

Run: `cd apps/api && uv add bcrypt pyjwt`
Expected: `pyproject.toml` lists `bcrypt` and `pyjwt`.

- [ ] **Step 2: Write the failing tests**

`apps/api/tests/auth/test_passwords.py`:

```python
from study_tutor.auth.passwords import dummy_hash, hash_password, verify_password


def test_hash_and_verify_round_trip() -> None:
    hashed = hash_password("correct horse")
    assert hashed != "correct horse"
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong horse", hashed)


def test_malformed_hash_is_rejected() -> None:
    assert not verify_password("correct horse", "not-a-bcrypt-hash")


def test_dummy_hash_never_matches_and_is_cached() -> None:
    assert dummy_hash() is dummy_hash()
    assert not verify_password("", dummy_hash())
```

`apps/api/tests/auth/test_tokens.py`:

```python
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from study_tutor.auth.tokens import create_access_token, decode_access_token
from study_tutor.errors import AuthError

SECRET = "s" * 40
NOW = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)


def test_round_trip() -> None:
    token = create_access_token("L1", SECRET, timedelta(hours=1), NOW)
    assert decode_access_token(token, SECRET, NOW + timedelta(minutes=59)) == "L1"


def test_wrong_secret_is_rejected() -> None:
    token = create_access_token("L1", SECRET, timedelta(hours=1), NOW)
    with pytest.raises(AuthError):
        decode_access_token(token, "t" * 40, NOW)


def test_expired_token_is_rejected() -> None:
    token = create_access_token("L1", SECRET, timedelta(days=1), NOW)
    with pytest.raises(AuthError, match="expired"):
        decode_access_token(token, SECRET, NOW + timedelta(days=1, seconds=1))


def test_tampered_token_is_rejected() -> None:
    token = create_access_token("L1", SECRET, timedelta(hours=1), NOW)
    with pytest.raises(AuthError):
        decode_access_token(token[:-2] + "xx", SECRET, NOW)


def test_token_without_subject_is_rejected() -> None:
    token = jwt.encode({"iat": int(NOW.timestamp()), "exp": int(NOW.timestamp()) + 60}, SECRET, "HS256")
    with pytest.raises(AuthError):
        decode_access_token(token, SECRET, NOW)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/auth -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'study_tutor.auth'`.

- [ ] **Step 4: Implement**

`apps/api/src/study_tutor/auth/passwords.py`:

```python
from functools import lru_cache

import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """A real bcrypt hash, so logins for unknown usernames take as long as real ones."""
    return hash_password("timing-equaliser-not-a-real-password")
```

`apps/api/src/study_tutor/auth/tokens.py`:

```python
from datetime import datetime, timedelta

import jwt

from study_tutor.errors import AuthError

ALGORITHM = "HS256"
_EXPIRED = "Your session has expired. Please log in again."


def create_access_token(learner_id: str, secret: str, ttl: timedelta, now: datetime) -> str:
    claims = {"sub": learner_id, "iat": int(now.timestamp()), "exp": int((now + ttl).timestamp())}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str, now: datetime) -> str:
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            # Time claims are checked below against the injected clock, not the wall clock.
            options={"require": ["sub", "exp", "iat"], "verify_exp": False, "verify_iat": False},
        )
    except jwt.PyJWTError as exc:
        raise AuthError(_EXPIRED) from exc
    subject = claims.get("sub")
    expires = claims.get("exp")
    if not isinstance(subject, str) or not subject or not isinstance(expires, int):
        raise AuthError(_EXPIRED)
    if expires <= int(now.timestamp()):
        raise AuthError(_EXPIRED)
    return subject
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/auth -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 6: Commit**

```bash
git add apps/api/pyproject.toml apps/api/uv.lock apps/api/src/study_tutor/auth apps/api/tests/auth
git commit -m "feat(api): bcrypt password hashing and JWT session tokens"
```

---

### Task 6: Quiz schemas and grading

**Files:**
- Create: `apps/api/src/study_tutor/tutor/schemas.py`
- Create: `apps/api/src/study_tutor/tutor/grading.py`
- Test: `apps/api/tests/tutor/test_schemas.py`, `apps/api/tests/tutor/test_grading.py`

**Interfaces:**
- Consumes: `LLMOutputError`.
- Produces (all Pydantic v2):
  - `OutputModel` base (`json_schema_serialization_defaults_required=True`).
  - `Difficulty = Literal["intro", "core", "stretch"]`; `TopicReason = Literal["review_due", "new", "reinforce"]`.
  - LLM output schemas: `SyllabusTopic(title, summary)`, `Syllabus(topics: list[SyllabusTopic])`, `MCQuestion(kind="mcq", prompt, options: list[str], correct_index: int, option_rationales: list[str], explanation)`, `RubricCriterion(description)`, `ShortAnswerQuestion(kind="short", prompt, rubric: list[RubricCriterion], reference_answer)`, `QuizDraft(mcq: list[MCQuestion], short_answer: ShortAnswerQuestion)` with `.questions() -> list[MCQuestion | ShortAnswerQuestion]`, `RubricGrade(criteria: list[CriterionResult], explanation, misconception: str | None, hint: str | None)`.
  - `Question` (discriminated union on `kind`), `question_adapter: TypeAdapter[Question]`.
  - Learner input: `MCAnswer(kind="mcq", selected_index: int)`, `ShortAnswer(kind="short", text: str)`, `Answer` union, `answer_adapter`, `Decision(action: Literal["continue", "finish"])`.
  - Commands: `StartCommand(kind="start")`, `AnswerCommand(kind="answer", answer: Answer)`, `DecisionCommand(kind="decision", action: Literal["continue", "finish"])`, `AdvanceCommand` union.
  - Outputs: `CriterionResult(criterion, met: bool, comment)`, `AnswerFeedback(question_index, kind, score, correct, explanation, misconception, hint, criteria, correct_answer)`, `MCQuestionPublic(kind, prompt, options)`, `ShortAnswerQuestionPublic(kind, prompt, criteria: list[str])`, `QuestionPublic` union, `to_public(question: Question) -> QuestionPublic`.
  - Context: `TopicContext(topic_id, position, title, summary, reason: TopicReason, difficulty: Difficulty, misconceptions: list[str], is_review: bool)`, `SourceChunk(document_id, filename, chunk_index, text)`, `LessonRequest(subject, goals, topic: TopicContext, sources: list[SourceChunk] = [])`, `QuizRequest(LessonRequest + lesson: str)`.
  - `grading.PASS_THRESHOLD = 0.7`, `grade_mcq(index: int, question: MCQuestion, answer: MCAnswer) -> AnswerFeedback`, `feedback_from_rubric(index: int, question: ShortAnswerQuestion, grade: RubricGrade) -> AnswerFeedback`, `topic_score(feedback: Sequence[AnswerFeedback]) -> float`, `difficulty_for(last_score: float | None) -> Difficulty`.

- [ ] **Step 1: Write the failing tests**

`apps/api/tests/tutor/test_schemas.py`:

```python
import pytest
from pydantic import ValidationError

from study_tutor.tutor.schemas import (
    AnswerCommand,
    MCAnswer,
    MCQuestion,
    QuizDraft,
    RubricCriterion,
    ShortAnswer,
    ShortAnswerQuestion,
    Syllabus,
    SyllabusTopic,
    answer_adapter,
    to_public,
)


def mcq(**overrides: object) -> MCQuestion:
    data: dict[str, object] = {
        "prompt": "Which keyword defines a function?",
        "options": ["def", "func", "lambda", "fn"],
        "correct_index": 0,
        "option_rationales": ["Correct.", "Not Python.", "Anonymous only.", "Not Python."],
        "explanation": "Python uses def for named functions.",
    }
    data.update(overrides)
    return MCQuestion.model_validate(data)


def short() -> ShortAnswerQuestion:
    return ShortAnswerQuestion(
        prompt="Explain what a loop does.",
        rubric=[RubricCriterion(description="Mentions repetition")],
        reference_answer="A loop repeats a block of code.",
    )


def test_mcq_requires_four_unique_options() -> None:
    with pytest.raises(ValidationError):
        mcq(options=["a", "b", "c"])
    with pytest.raises(ValidationError, match="unique"):
        mcq(options=["def", "DEF", "lambda", "fn"])


def test_mcq_correct_index_in_range() -> None:
    with pytest.raises(ValidationError):
        mcq(correct_index=4)


def test_syllabus_needs_three_to_eight_unique_topics() -> None:
    topic = SyllabusTopic(title="Loops", summary="Repeating work with loops.")
    with pytest.raises(ValidationError):
        Syllabus(topics=[topic, topic.model_copy(update={"title": "Other"})])
    with pytest.raises(ValidationError, match="unique"):
        Syllabus(topics=[topic, topic, topic.model_copy(update={"title": "Other"})])


def test_quiz_draft_orders_questions() -> None:
    draft = QuizDraft(mcq=[mcq(), mcq(prompt="Second question here?")], short_answer=short())
    assert [q.kind for q in draft.questions()] == ["mcq", "mcq", "short"]


def test_public_views_hide_answers() -> None:
    public_mcq = to_public(mcq()).model_dump()
    public_short = to_public(short()).model_dump()

    assert set(public_mcq) == {"kind", "prompt", "options"}
    assert set(public_short) == {"kind", "prompt", "criteria"}
    assert public_short["criteria"] == ["Mentions repetition"]


def test_answers_are_validated() -> None:
    assert isinstance(answer_adapter.validate_python({"kind": "mcq", "selected_index": 2}), MCAnswer)
    assert answer_adapter.validate_python({"kind": "short", "text": "  it repeats  "}) == ShortAnswer(
        text="it repeats"
    )
    with pytest.raises(ValidationError):
        answer_adapter.validate_python({"kind": "short", "text": "   "})
    with pytest.raises(ValidationError):
        answer_adapter.validate_python({"kind": "short", "text": "x" * 2001})
    with pytest.raises(ValidationError):
        answer_adapter.validate_python({"kind": "mcq", "selected_index": 7})


def test_answer_command_parses_nested_answer() -> None:
    command = AnswerCommand.model_validate({"kind": "answer", "answer": {"kind": "mcq", "selected_index": 1}})
    assert command.answer == MCAnswer(selected_index=1)
```

`apps/api/tests/tutor/test_grading.py`:

```python
import pytest
from tutor.test_schemas import mcq, short  # tests/ is on pythonpath; helpers are imported by package path

from study_tutor.errors import LLMOutputError
from study_tutor.tutor.grading import difficulty_for, feedback_from_rubric, grade_mcq, topic_score
from study_tutor.tutor.schemas import (
    AnswerFeedback,
    CriterionResult,
    MCAnswer,
    RubricCriterion,
    RubricGrade,
    ShortAnswerQuestion,
)


def test_correct_mcq() -> None:
    feedback = grade_mcq(0, mcq(), MCAnswer(selected_index=0))

    assert (feedback.score, feedback.correct, feedback.misconception) == (1.0, True, None)
    assert feedback.correct_answer == "def"
    assert "Python uses def" in feedback.explanation


def test_wrong_mcq_explains_the_mistake() -> None:
    feedback = grade_mcq(1, mcq(), MCAnswer(selected_index=2))

    assert (feedback.question_index, feedback.score, feedback.correct) == (1, 0.0, False)
    assert feedback.misconception == 'Chose "lambda": Anonymous only.'
    assert "Anonymous only." in feedback.explanation
    assert "Python uses def" in feedback.explanation


def test_rubric_score_is_computed_from_met_criteria() -> None:
    question = ShortAnswerQuestion(
        prompt="Explain loops.",
        rubric=[RubricCriterion(description=d) for d in ("Repetition", "Condition", "Example")],
        reference_answer="A loop repeats while a condition holds, e.g. for i in range(3).",
    )
    grade = RubricGrade(
        criteria=[
            CriterionResult(criterion="model text ignored", met=True, comment="Good."),
            CriterionResult(criterion="x", met=True, comment="Yes."),
            CriterionResult(criterion="y", met=False, comment="No example given."),
        ],
        explanation="You described repetition and the stop condition but gave no example.",
        misconception=None,
        hint="Try writing a two-line for loop.",
    )

    feedback = feedback_from_rubric(2, question, grade)

    assert feedback.score == pytest.approx(2 / 3)
    assert not feedback.correct
    assert [c.criterion for c in feedback.criteria] == ["Repetition", "Condition", "Example"]
    assert feedback.hint == "Try writing a two-line for loop."
    assert feedback.correct_answer == question.reference_answer


def test_rubric_count_mismatch_is_invalid_output() -> None:
    grade = RubricGrade(
        criteria=[CriterionResult(criterion="a", met=True, comment="ok"),
                  CriterionResult(criterion="b", met=True, comment="ok")],
        explanation="Looks fine overall.",
        misconception=None,
        hint=None,
    )
    with pytest.raises(LLMOutputError):
        feedback_from_rubric(2, short(), grade)


def _fb(score: float) -> AnswerFeedback:
    return AnswerFeedback(question_index=0, kind="mcq", score=score, correct=score >= 0.7,
                          explanation="e", correct_answer="a")


def test_topic_score_is_the_mean() -> None:
    assert topic_score([_fb(1.0), _fb(0.0), _fb(0.5)]) == pytest.approx(0.5)
    assert topic_score([]) == 0.0


@pytest.mark.parametrize(
    ("last_score", "difficulty"),
    [(None, "intro"), (0.4, "intro"), (0.5, "core"), (0.79, "core"), (0.8, "stretch"), (1.0, "stretch")],
)
def test_difficulty_for(last_score: float | None, difficulty: str) -> None:
    assert difficulty_for(last_score) == difficulty
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/tutor -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'study_tutor.tutor.schemas'`.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/tutor/schemas.py`:

```python
"""Schemas shared by the LLM layer, the tutor graph and the API."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

Difficulty = Literal["intro", "core", "stretch"]
TopicReason = Literal["review_due", "new", "reinforce"]

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class OutputModel(BaseModel):
    """Response models: fields with defaults are still marked required in the OpenAPI schema."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


# --- Syllabus -----------------------------------------------------------------------------------


class SyllabusTopic(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=300)]


class Syllabus(BaseModel):
    topics: list[SyllabusTopic] = Field(min_length=3, max_length=8)

    @model_validator(mode="after")
    def _unique_titles(self) -> "Syllabus":
        titles = [t.title.casefold() for t in self.topics]
        if len(set(titles)) != len(titles):
            raise ValueError("Syllabus topic titles must be unique")
        return self


# --- Questions ----------------------------------------------------------------------------------


class MCQuestion(BaseModel):
    kind: Literal["mcq"] = "mcq"
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    options: list[ShortText] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    option_rationales: list[ShortText] = Field(min_length=4, max_length=4)
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=600)]

    @model_validator(mode="after")
    def _unique_options(self) -> "MCQuestion":
        if len({o.casefold() for o in self.options}) != len(self.options):
            raise ValueError("Multiple-choice options must be unique")
        return self


class RubricCriterion(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class ShortAnswerQuestion(BaseModel):
    kind: Literal["short"] = "short"
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    rubric: list[RubricCriterion] = Field(min_length=1, max_length=4)
    reference_answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=800)]


Question = Annotated[MCQuestion | ShortAnswerQuestion, Field(discriminator="kind")]
question_adapter: TypeAdapter[MCQuestion | ShortAnswerQuestion] = TypeAdapter(Question)


class QuizDraft(BaseModel):
    """What the model drafts per topic: two multiple-choice questions and one short answer."""

    mcq: list[MCQuestion] = Field(min_length=2, max_length=2)
    short_answer: ShortAnswerQuestion

    def questions(self) -> list[MCQuestion | ShortAnswerQuestion]:
        return [*self.mcq, self.short_answer]


class MCQuestionPublic(OutputModel):
    kind: Literal["mcq"] = "mcq"
    prompt: str
    options: list[str]


class ShortAnswerQuestionPublic(OutputModel):
    kind: Literal["short"] = "short"
    prompt: str
    criteria: list[str]


QuestionPublic = Annotated[MCQuestionPublic | ShortAnswerQuestionPublic, Field(discriminator="kind")]


def to_public(question: MCQuestion | ShortAnswerQuestion) -> MCQuestionPublic | ShortAnswerQuestionPublic:
    if isinstance(question, MCQuestion):
        return MCQuestionPublic(prompt=question.prompt, options=list(question.options))
    return ShortAnswerQuestionPublic(
        prompt=question.prompt, criteria=[c.description for c in question.rubric]
    )


# --- Learner input ------------------------------------------------------------------------------


class MCAnswer(BaseModel):
    kind: Literal["mcq"] = "mcq"
    selected_index: int = Field(ge=0, le=3)


class ShortAnswer(BaseModel):
    kind: Literal["short"] = "short"
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


Answer = Annotated[MCAnswer | ShortAnswer, Field(discriminator="kind")]
answer_adapter: TypeAdapter[MCAnswer | ShortAnswer] = TypeAdapter(Answer)


class Decision(BaseModel):
    action: Literal["continue", "finish"]


class StartCommand(BaseModel):
    kind: Literal["start"] = "start"


class AnswerCommand(BaseModel):
    kind: Literal["answer"] = "answer"
    answer: Answer


class DecisionCommand(BaseModel):
    kind: Literal["decision"] = "decision"
    action: Literal["continue", "finish"]


AdvanceCommand = Annotated[StartCommand | AnswerCommand | DecisionCommand, Field(discriminator="kind")]


# --- Grading ------------------------------------------------------------------------------------


class CriterionResult(OutputModel):
    criterion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    met: bool
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class RubricGrade(BaseModel):
    criteria: list[CriterionResult] = Field(min_length=1, max_length=4)
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=800)]
    misconception: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    hint: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class AnswerFeedback(OutputModel):
    question_index: int
    kind: Literal["mcq", "short"]
    score: float = Field(ge=0.0, le=1.0)
    correct: bool
    explanation: str
    misconception: str | None = None
    hint: str | None = None
    criteria: list[CriterionResult] = Field(default_factory=list)
    correct_answer: str


# --- Topic context ------------------------------------------------------------------------------


class TopicContext(BaseModel):
    topic_id: str
    position: int
    title: str
    summary: str
    reason: TopicReason
    difficulty: Difficulty
    misconceptions: list[str] = Field(default_factory=list)
    is_review: bool


class SourceChunk(BaseModel):
    document_id: str
    filename: str
    chunk_index: int
    text: str


class LessonRequest(BaseModel):
    subject: str
    goals: str
    topic: TopicContext
    sources: list[SourceChunk] = Field(default_factory=list)


class QuizRequest(LessonRequest):
    lesson: str
```

`apps/api/src/study_tutor/tutor/grading.py`:

```python
from collections.abc import Sequence

from study_tutor.errors import LLMOutputError
from study_tutor.tutor.schemas import (
    AnswerFeedback,
    CriterionResult,
    Difficulty,
    MCAnswer,
    MCQuestion,
    RubricGrade,
    ShortAnswerQuestion,
)

PASS_THRESHOLD = 0.7


def grade_mcq(index: int, question: MCQuestion, answer: MCAnswer) -> AnswerFeedback:
    chosen = question.options[answer.selected_index]
    rationale = question.option_rationales[answer.selected_index]
    correct = answer.selected_index == question.correct_index
    return AnswerFeedback(
        question_index=index,
        kind="mcq",
        score=1.0 if correct else 0.0,
        correct=correct,
        explanation=question.explanation if correct else f"{rationale} {question.explanation}",
        misconception=None if correct else f'Chose "{chosen}": {rationale}',
        correct_answer=question.options[question.correct_index],
    )


def feedback_from_rubric(index: int, question: ShortAnswerQuestion, grade: RubricGrade) -> AnswerFeedback:
    if len(grade.criteria) != len(question.rubric):
        raise LLMOutputError("The tutor model graded against the wrong rubric. Please try again.")
    criteria = [
        CriterionResult(criterion=rubric.description, met=result.met, comment=result.comment)
        for rubric, result in zip(question.rubric, grade.criteria, strict=True)
    ]
    score = sum(c.met for c in criteria) / len(criteria)
    return AnswerFeedback(
        question_index=index,
        kind="short",
        score=score,
        correct=score >= PASS_THRESHOLD,
        explanation=grade.explanation,
        misconception=grade.misconception or None,
        hint=grade.hint or None,
        criteria=criteria,
        correct_answer=question.reference_answer,
    )


def topic_score(feedback: Sequence[AnswerFeedback]) -> float:
    return sum(f.score for f in feedback) / len(feedback) if feedback else 0.0


def difficulty_for(last_score: float | None) -> Difficulty:
    if last_score is None or last_score < 0.5:
        return "intro"
    if last_score < 0.8:
        return "core"
    return "stretch"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/tutor -v && uv run mypy src && uv run ruff check .`
Expected: PASS, and mypy and ruff are clean.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/tutor apps/api/tests/tutor
git commit -m "feat(api): quiz schemas, public views and grading"
```
