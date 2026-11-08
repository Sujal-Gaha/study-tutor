from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import SecretStr

from study_tutor.api.app import create_app
from study_tutor.config import Settings
from study_tutor.db.database import Database
from study_tutor.db.learners import Learner, LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.llm.fake import FakeCourse, FakeTutorModel
from study_tutor.tutor.graph import TutorGraph, compile_tutor_graph
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.service import TutorService

TEST_SECRET = "test-secret-" + "x" * 32
FIXTURES = Path(__file__).parent / "fixtures"
PASSWORD = "correct horse"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret=SecretStr(TEST_SECRET),
        database_path=str(tmp_path / "tutor.db"),
        checkpoint_path=str(tmp_path / "checkpoints.db"),
        chroma_path=str(tmp_path / "chroma"),
    )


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
def materials(settings: Settings) -> ChromaMaterialStore:
    return ChromaMaterialStore(settings.chroma_path, DeterministicFakeEmbedding(size=32))


@pytest.fixture
def app(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock, materials: ChromaMaterialStore
) -> FastAPI:
    return create_app(settings, model=fake_model, clock=clock, materials=materials)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
async def db(settings: Settings) -> AsyncIterator[Database]:
    database = await Database.open(settings.database_path)
    yield database
    await database.close()


async def make_learner(db: Database, clock: FixedClock, username: str = "ada") -> Learner:
    return await LearnerRepo(db, clock).create(username, "hash-not-checked-here")


@pytest.fixture
def tiny_course() -> FakeCourse:
    return FakeCourse.from_json(FIXTURES / "tiny_course.json")


@pytest.fixture
def fake_model(tiny_course: FakeCourse) -> FakeTutorModel:
    return FakeTutorModel(tiny_course)


@dataclass
class TutorHarness:
    db: Database
    clock: FixedClock
    model: FakeTutorModel
    learner_id: str
    profiles: ProfileRepo
    progress: ProgressRepo
    sessions: SessionRepo
    context: TutorContext
    graph: TutorGraph


@pytest.fixture
async def harness(db: Database, clock: FixedClock, fake_model: FakeTutorModel) -> TutorHarness:
    learner = await make_learner(db, clock)
    profiles, progress, sessions = ProfileRepo(db, clock), ProgressRepo(db, clock), SessionRepo(db, clock)
    topics = [(t.title, t.summary) for t in fake_model.course.syllabus.topics]
    await profiles.create(learner.id, "Python", "Automate small tasks", topics)
    context = TutorContext(
        model=fake_model,
        profiles=profiles,
        progress=progress,
        sessions=sessions,
        clock=clock,
        max_topics_per_session=2,
    )
    graph = compile_tutor_graph(InMemorySaver())
    return TutorHarness(db, clock, fake_model, learner.id, profiles, progress, sessions, context, graph)


@asynccontextmanager
async def open_service(
    settings: Settings, clock: FixedClock, model: FakeTutorModel, max_topics: int = 2
) -> AsyncIterator[TutorService]:
    database = await Database.open(settings.database_path)
    try:
        async with AsyncSqliteSaver.from_conn_string(settings.checkpoint_path) as saver:
            await saver.setup()  # adelete_thread() fails with "no such table" until the tables exist
            context = TutorContext(
                model=model,
                profiles=ProfileRepo(database, clock),
                progress=ProgressRepo(database, clock),
                sessions=SessionRepo(database, clock),
                clock=clock,
                max_topics_per_session=max_topics,
            )
            yield TutorService(graph=compile_tutor_graph(saver), context=context, checkpointer=saver)
    finally:
        await database.close()


def signup(client: TestClient, username: str = "ada", password: str = PASSWORD) -> dict[str, Any]:
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"username": username, "password": password})
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, username: str = "ada", password: str = PASSWORD) -> None:
    client.cookies.clear()
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


def create_profile(client: TestClient) -> dict[str, Any]:
    response = client.put("/api/profile", json={"subject": "Python", "goals": "Automate small tasks"})
    assert response.status_code == 200, response.text
    return response.json()
