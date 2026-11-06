# Phase 3 — HTTP API (Tasks 13–17)

Read `00-index.md` first. This phase depends on Tasks 1–12.

---

### Task 13: App factory, lifespan, error handling, request logging

**Files:**
- Create: `apps/api/src/study_tutor/api/__init__.py` (empty)
- Create: `apps/api/src/study_tutor/api/routes/__init__.py` (empty)
- Create: `apps/api/src/study_tutor/api/app.py`
- Create: `apps/api/src/study_tutor/api/app_state.py`
- Create: `apps/api/src/study_tutor/api/deps.py`
- Create: `apps/api/src/study_tutor/api/errors.py`
- Create: `apps/api/src/study_tutor/api/routes/health.py`
- Modify: `apps/api/src/study_tutor/main.py` (re-export `create_app`)
- Modify: `apps/api/tests/conftest.py` (add `app`, `client`)
- Delete: `apps/api/tests/test_health.py` (moved)
- Test: `apps/api/tests/api/test_app.py`

**Interfaces:**
- Consumes: everything in Phases 1–2.
- Produces:
  - `create_app(settings: Settings | None = None, *, model: TutorModel | None = None, clock: Clock = utc_now) -> FastAPI`. Its lifespan opens `Database`, `AsyncSqliteSaver` and the model (`OllamaTutorModel(settings)` unless injected), and stores `Services` on `app.state.services`.
  - `app_state.Services` (frozen dataclass): `settings`, `clock`, `learners: LearnerRepo`, `profiles: ProfileRepo`, `progress: ProgressRepo`, `sessions: SessionRepo`, `model: TutorModel`, `tutor: TutorService`. It lives in its own module so `app.py` and `deps.py` don't import each other.
  - `deps.get_services(request) -> Services`, `deps.ServicesDep`, `deps.current_learner(...) -> Learner`, `deps.CurrentLearner`, `deps.SESSION_COOKIE = "tutor_session"`.
  - `errors.ErrorOut(detail: str, code: str)`, `errors.ERROR_RESPONSES` (OpenAPI `responses` mapping for 401/404/409/422/502/503), `errors.register_error_handlers(app)`.
  - Logger `study_tutor.http` logs one JSON line per request: `{"method", "route" (template), "status", "latency_ms"}`.
  - Fixtures: `app` (built with `settings`, `fake_model`, `clock`) and `client` (`TestClient(app)` used as a context manager so the lifespan runs).

- [ ] **Step 1: Write the failing tests**

Add to `apps/api/tests/conftest.py`:

```python
from collections.abc import Iterator

from fastapi import FastAPI
from fastapi.testclient import TestClient

from study_tutor.api.app import create_app


@pytest.fixture
def app(settings: Settings, fake_model: FakeTutorModel, clock: FixedClock) -> FastAPI:
    return create_app(settings, model=fake_model, clock=clock)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
```

Delete `apps/api/tests/test_health.py`. Create `apps/api/tests/api/test_app.py`:

```python
import json
import logging

import pytest
from conftest import FixedClock
from fastapi import APIRouter
from fastapi.testclient import TestClient

from study_tutor.api.app import create_app
from study_tutor.config import Settings
from study_tutor.errors import ConflictError
from study_tutor.llm.fake import FakeTutorModel


def test_health(client: TestClient, settings: Settings) -> None:
    response = client.get("/api/health")
    assert response.json() == {"status": "ok", "model": settings.ollama_model}


def test_app_errors_use_the_error_envelope(settings: Settings, fake_model: FakeTutorModel, clock: FixedClock) -> None:
    app = create_app(settings, model=fake_model, clock=clock)
    router = APIRouter()

    @router.get("/api/boom")
    async def boom() -> None:
        raise ConflictError("Already done.")

    app.include_router(router)
    with TestClient(app) as client:
        response = client.get("/api/boom")

    assert response.status_code == 409
    assert response.json() == {"detail": "Already done.", "code": "conflict"}


def test_unexpected_errors_hide_details(settings: Settings, fake_model: FakeTutorModel, clock: FixedClock) -> None:
    app = create_app(settings, model=fake_model, clock=clock)
    router = APIRouter()

    @router.get("/api/crash")
    async def crash() -> None:
        raise RuntimeError("secret internals")

    app.include_router(router)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/crash")

    assert response.status_code == 500
    assert response.json() == {"detail": "Something went wrong. Please try again.", "code": "internal_error"}


def test_requests_are_logged_by_route_template(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.http")

    client.get("/api/health?token=abc")

    entry = json.loads(caplog.records[-1].getMessage())
    assert entry["method"] == "GET" and entry["route"] == "/api/health" and entry["status"] == 200
    assert "abc" not in caplog.text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/api -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'study_tutor.api'`.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/api/errors.py`:

```python
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from study_tutor.errors import AppError

logger = logging.getLogger(__name__)


class ErrorOut(BaseModel):
    detail: str
    code: str


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {"model": ErrorOut} for status in (401, 404, 409, 422, 502, 503)
}


def _clean_message(message: str) -> str:
    return message.removeprefix("Value error, ")


async def _app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status_code)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Never echo `input`: it can contain passwords or answers.
    errors = [
        {"loc": [str(part) for part in error.get("loc", ())], "msg": _clean_message(str(error.get("msg", "")))}
        for error in exc.errors()
    ]
    first = errors[0] if errors else {"loc": [], "msg": "Invalid request."}
    field = first["loc"][-1] if first["loc"] else "request"
    return JSONResponse(
        {"detail": f"{field}: {first['msg']}", "code": "invalid_input", "errors": errors},
        status_code=422,
    )


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse(
        {"detail": "Something went wrong. Please try again.", "code": "internal_error"}, status_code=500
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unexpected_error)
```

`apps/api/src/study_tutor/api/deps.py`:

```python
from typing import Annotated, cast

from fastapi import Depends, Request

from study_tutor.api.app_state import Services
from study_tutor.auth.tokens import decode_access_token
from study_tutor.db.learners import Learner
from study_tutor.errors import AuthError

SESSION_COOKIE = "tutor_session"


def get_services(request: Request) -> Services:
    return cast(Services, request.app.state.services)


ServicesDep = Annotated[Services, Depends(get_services)]


async def current_learner(request: Request, services: ServicesDep) -> Learner:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AuthError("Please log in to continue.")
    learner_id = decode_access_token(token, services.settings.jwt_secret.get_secret_value(), services.clock())
    learner = await services.learners.get(learner_id)
    if learner is None:
        raise AuthError("Please log in to continue.")
    return learner


CurrentLearner = Annotated[Learner, Depends(current_learner)]
```

`Services` lives in its own module so `deps.py` and `app.py` don't import each other. Create `apps/api/src/study_tutor/api/app_state.py`:

```python
from dataclasses import dataclass

from study_tutor.clock import Clock
from study_tutor.config import Settings
from study_tutor.db.learners import LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.llm.protocol import TutorModel
from study_tutor.tutor.service import TutorService


@dataclass(frozen=True)
class Services:
    settings: Settings
    clock: Clock
    learners: LearnerRepo
    profiles: ProfileRepo
    progress: ProgressRepo
    sessions: SessionRepo
    model: TutorModel
    tutor: TutorService
```

`apps/api/src/study_tutor/api/routes/health.py`:

```python
from fastapi import APIRouter
from pydantic import BaseModel

from study_tutor.api.deps import ServicesDep

router = APIRouter(prefix="/api", tags=["health"])


class HealthResponse(BaseModel):
    status: str
    model: str


@router.get("/health", response_model=HealthResponse, operation_id="getHealth")
async def health(services: ServicesDep) -> HealthResponse:
    return HealthResponse(status="ok", model=services.settings.ollama_model)
```

`apps/api/src/study_tutor/api/app.py`:

```python
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from study_tutor.api.app_state import Services
from study_tutor.api.errors import ERROR_RESPONSES, register_error_handlers
from study_tutor.api.routes import health
from study_tutor.clock import Clock, utc_now
from study_tutor.config import Settings, get_settings
from study_tutor.db.database import Database
from study_tutor.db.learners import LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.llm.ollama import OllamaTutorModel
from study_tutor.llm.protocol import TutorModel
from study_tutor.logging_setup import configure_logging
from study_tutor.tutor.graph import compile_tutor_graph
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.service import TutorService

http_logger = logging.getLogger("study_tutor.http")

ROUTERS = [health.router]


def create_app(
    settings: Settings | None = None, *, model: TutorModel | None = None, clock: Clock = utc_now
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        async with AsyncExitStack() as stack:
            db = await Database.open(settings.database_path)
            stack.push_async_callback(db.close)
            Path(settings.checkpoint_path).parent.mkdir(parents=True, exist_ok=True)
            saver = await stack.enter_async_context(AsyncSqliteSaver.from_conn_string(settings.checkpoint_path))
            await saver.setup()  # adelete_thread() fails with "no such table" until the tables exist
            tutor_model = model or OllamaTutorModel(settings)
            profiles = ProfileRepo(db, clock)
            progress = ProgressRepo(db, clock)
            sessions = SessionRepo(db, clock)
            context = TutorContext(
                model=tutor_model,
                profiles=profiles,
                progress=progress,
                sessions=sessions,
                clock=clock,
                max_topics_per_session=settings.max_topics_per_session,
            )
            app.state.services = Services(
                settings=settings,
                clock=clock,
                learners=LearnerRepo(db, clock),
                profiles=profiles,
                progress=progress,
                sessions=sessions,
                model=tutor_model,
                tutor=TutorService(graph=compile_tutor_graph(saver), context=context, checkpointer=saver),
            )
            yield

    app = FastAPI(title="Study Tutor API", version="0.1.0", lifespan=lifespan)
    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        http_logger.info(
            json.dumps(
                {
                    "method": request.method,
                    "route": getattr(route, "path", "unmatched"),
                    "status": response.status_code,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                }
            )
        )
        return response

    for router in ROUTERS:
        app.include_router(router, responses=ERROR_RESPONSES)
    return app
```

Replace `apps/api/src/study_tutor/main.py`:

```python
from study_tutor.api.app import create_app

__all__ = ["create_app", "run"]


def run() -> None:
    import uvicorn

    uvicorn.run("study_tutor.main:create_app", factory=True, host="127.0.0.1", port=8000, reload=True)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest -v && uv run mypy src && uv run ruff check .`
Expected: PASS, and mypy and ruff are clean. Then run `make api-types && pnpm typecheck` from the repo root. Expected: passes. `HealthResponse` keeps its schema name, so the web client still compiles.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor apps/api/tests packages/api-types
git commit -m "feat(api): app factory with lifespan services, error envelope and request logging"
```

---

### Task 14: Registration, login, logout, current learner

**Files:**
- Create: `apps/api/src/study_tutor/api/cookies.py`
- Create: `apps/api/src/study_tutor/api/models.py`
- Create: `apps/api/src/study_tutor/api/routes/auth.py`
- Modify: `apps/api/src/study_tutor/api/app.py` (`ROUTERS = [health.router, auth.router]`)
- Modify: `apps/api/tests/conftest.py` (add `signup`)
- Test: `apps/api/tests/api/test_auth.py`

**Interfaces:**
- Consumes: `hash_password`, `verify_password`, `dummy_hash`, `create_access_token` (Task 5), `ServicesDep`, `CurrentLearner`, `SESSION_COOKIE` (Task 13), `OutputModel`.
- Produces:
  - `cookies.set_session_cookie(response, token, settings)`, `cookies.clear_session_cookie(response, settings)`. The cookie is httpOnly, `SameSite=Lax`, `Path=/api`, `Secure` when `TUTOR_COOKIE_SECURE=true`, with `Max-Age` equal to the token TTL.
  - `models.Credentials(username, password)` (registration rules), `models.LoginIn(username, password)` (lenient; every mismatch is a 401), `models.LearnerOut(id, username, has_profile)`.
  - Routes: `POST /api/auth/register` (201, `register`), `POST /api/auth/login` (`login`), `POST /api/auth/logout` (204, `logout`), `GET /api/auth/me` (`getMe`).
  - Test helper `signup(client, username="ada", password="correct horse") -> dict` (clears cookies, registers, returns the JSON body).

- [ ] **Step 1: Write the failing tests**

Add to `apps/api/tests/conftest.py`:

```python
from typing import Any

PASSWORD = "correct horse"


def signup(client: TestClient, username: str = "ada", password: str = PASSWORD) -> dict[str, Any]:
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"username": username, "password": password})
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, username: str = "ada", password: str = PASSWORD) -> None:
    client.cookies.clear()
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
```

`apps/api/tests/api/test_auth.py`:

```python
import logging

import pytest
from conftest import PASSWORD, FixedClock, login, signup
from fastapi.testclient import TestClient


def test_register_sets_a_secure_session_cookie(client: TestClient) -> None:
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"username": "ada", "password": PASSWORD})

    assert response.status_code == 201
    assert response.json()["username"] == "ada" and response.json()["has_profile"] is False
    cookie = response.headers["set-cookie"]
    assert "tutor_session=" in cookie and "HttpOnly" in cookie and "Path=/api" in cookie
    assert "samesite=lax" in cookie.lower()


def test_me_returns_the_logged_in_learner(client: TestClient) -> None:
    created = signup(client)
    assert client.get("/api/auth/me").json() == created


def test_usernames_are_unique_case_insensitively(client: TestClient) -> None:
    signup(client, "Ada")
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"username": "ada", "password": PASSWORD})

    assert response.status_code == 409
    assert response.json() == {"detail": "That username is already taken.", "code": "conflict"}


def test_login_failures_do_not_reveal_which_part_was_wrong(client: TestClient) -> None:
    signup(client)
    client.cookies.clear()

    wrong_password = client.post("/api/auth/login", json={"username": "ada", "password": "wrong horse"})
    unknown_user = client.post("/api/auth/login", json={"username": "bob", "password": PASSWORD})
    short_password = client.post("/api/auth/login", json={"username": "ada", "password": "x"})

    assert wrong_password.status_code == unknown_user.status_code == short_password.status_code == 401
    assert wrong_password.json() == unknown_user.json() == short_password.json() == {
        "detail": "Incorrect username or password.", "code": "unauthorized",
    }


def test_login_then_logout(client: TestClient) -> None:
    signup(client)
    login(client)
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_requests_without_or_with_bad_cookies_are_rejected(client: TestClient) -> None:
    client.cookies.clear()
    missing = client.get("/api/auth/me")
    tampered = client.get("/api/auth/me", headers={"Cookie": "tutor_session=not-a-token"})

    assert missing.json() == {"detail": "Please log in to continue.", "code": "unauthorized"}
    assert tampered.status_code == 401


def test_sessions_expire(client: TestClient, clock: FixedClock) -> None:
    signup(client)
    clock.advance(days=8)

    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert "expired" in response.json()["detail"]


@pytest.mark.parametrize(
    ("username", "password"),
    [("ab", PASSWORD), ("has space", PASSWORD), ("ada", "short"), ("ada", "é" * 37)],
)
def test_invalid_credentials_are_rejected_without_echoing_them(
    client: TestClient, username: str, password: str
) -> None:
    response = client.post("/api/auth/register", json={"username": username, "password": password})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"
    assert password not in response.text


def test_passwords_are_never_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    signup(client, password="very secret horse")
    assert "very secret horse" not in caplog.text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/api/test_auth.py -v`
Expected: FAIL. The 404s come from the missing routes.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/api/cookies.py`:

```python
from fastapi import Response

from study_tutor.api.deps import SESSION_COOKIE
from study_tutor.config import Settings


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.jwt_ttl_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/api", httponly=True, secure=settings.cookie_secure, samesite="lax"
    )
```

`apps/api/src/study_tutor/api/models.py`:

```python
"""Request and response bodies that belong to the HTTP layer only."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from study_tutor.tutor.schemas import OutputModel

Username = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
]


class Credentials(BaseModel):
    username: Username
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def _bcrypt_limit(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Password must be at most 72 bytes.")
        return value


class LoginIn(BaseModel):
    """Lenient on purpose: any mismatch is reported as "Incorrect username or password"."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LearnerOut(OutputModel):
    id: str
    username: str
    has_profile: bool
```

`apps/api/src/study_tutor/api/routes/auth.py`:

```python
from datetime import timedelta

from fastapi import APIRouter, Response
from starlette.concurrency import run_in_threadpool

from study_tutor.api.app_state import Services
from study_tutor.api.cookies import clear_session_cookie, set_session_cookie
from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import Credentials, LearnerOut, LoginIn
from study_tutor.auth.passwords import dummy_hash, hash_password, verify_password
from study_tutor.auth.tokens import create_access_token
from study_tutor.errors import AuthError

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_cookie(response: Response, learner_id: str, services: Services) -> None:
    settings = services.settings
    token = create_access_token(
        learner_id,
        settings.jwt_secret.get_secret_value(),
        timedelta(minutes=settings.jwt_ttl_minutes),
        services.clock(),
    )
    set_session_cookie(response, token, settings)


@router.post("/register", status_code=201, response_model=LearnerOut, operation_id="register")
async def register(body: Credentials, response: Response, services: ServicesDep) -> LearnerOut:
    password_hash = await run_in_threadpool(hash_password, body.password)
    learner = await services.learners.create(body.username, password_hash)
    _issue_cookie(response, learner.id, services)
    return LearnerOut(id=learner.id, username=learner.username, has_profile=False)


@router.post("/login", response_model=LearnerOut, operation_id="login")
async def login(body: LoginIn, response: Response, services: ServicesDep) -> LearnerOut:
    learner = await services.learners.get_by_username(body.username.strip())
    stored_hash = learner.password_hash if learner else await run_in_threadpool(dummy_hash)
    # Passwords over bcrypt's 72-byte limit can never match a stored hash.
    too_long = len(body.password.encode()) > 72
    valid = not too_long and await run_in_threadpool(verify_password, body.password, stored_hash)
    if learner is None or not valid:
        raise AuthError("Incorrect username or password.")
    _issue_cookie(response, learner.id, services)
    has_profile = await services.profiles.get(learner.id) is not None
    return LearnerOut(id=learner.id, username=learner.username, has_profile=has_profile)


@router.post("/logout", status_code=204, operation_id="logout")
async def logout(response: Response, services: ServicesDep) -> None:
    clear_session_cookie(response, services.settings)


@router.get("/me", response_model=LearnerOut, operation_id="getMe")
async def me(learner: CurrentLearner, services: ServicesDep) -> LearnerOut:
    has_profile = await services.profiles.get(learner.id) is not None
    return LearnerOut(id=learner.id, username=learner.username, has_profile=has_profile)
```

In `apps/api/src/study_tutor/api/app.py`, change the routes import and list:

```python
from study_tutor.api.routes import auth, health

ROUTERS = [health.router, auth.router]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/api -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/api apps/api/tests
git commit -m "feat(api): cookie-based registration, login and logout"
```

---

### Task 15: Profile and progress endpoints

**Files:**
- Create: `apps/api/src/study_tutor/api/routes/profile.py`
- Create: `apps/api/src/study_tutor/api/routes/progress.py`
- Modify: `apps/api/src/study_tutor/api/models.py`
- Modify: `apps/api/src/study_tutor/api/app.py` (add routers)
- Modify: `apps/api/tests/conftest.py` (add `create_profile`)
- Test: `apps/api/tests/api/test_profile.py`, `apps/api/tests/api/test_progress.py`

**Interfaces:**
- Consumes: `ProfileRepo`, `ProgressRepo`, `recommend_next`, `status_from_progress`, `track`, `TutorService.delete_threads`, `SessionRepo.delete_all`.
- Produces:
  - Models: `ProfileIn(subject, goals)`, `TopicOut(id, position, title, summary)`, `ProfileOut(subject, goals, topics)` with `ProfileOut.from_profile(Profile)`, `TopicProgressOut(topic_id, position, title, summary, attempts, last_score, best_score, mastered, due_at, last_studied_at, review_due, misconceptions)`, `RecommendationOut(topic_id, title, reason)`, `ProgressOut(subject, topics, recommendation, mastered_count, total_topics)`.
  - Routes: `PUT /api/profile` (`createProfile`), `GET /api/profile` (`getProfile`), `GET /api/progress` (`getProgress`), `DELETE /api/progress?scope=progress|all` (204, `resetProgress`).
  - Test helper `create_profile(client) -> dict` (PUTs subject "Python", goals "Automate small tasks").

- [ ] **Step 1: Write the failing tests**

Add to `apps/api/tests/conftest.py`:

```python
def create_profile(client: TestClient) -> dict[str, Any]:
    response = client.put("/api/profile", json={"subject": "Python", "goals": "Automate small tasks"})
    assert response.status_code == 200, response.text
    return response.json()
```

`apps/api/tests/api/test_profile.py`:

```python
import logging

import pytest
from conftest import create_profile, signup
from fastapi.testclient import TestClient

from study_tutor.errors import LLMOutputError, LLMUnavailableError
from study_tutor.llm.fake import FakeTutorModel


def test_profile_requires_login(client: TestClient) -> None:
    client.cookies.clear()
    assert client.put("/api/profile", json={"subject": "Python", "goals": "Automate"}).status_code == 401


def test_create_and_read_profile(client: TestClient) -> None:
    signup(client)
    assert client.get("/api/profile").status_code == 404

    created = create_profile(client)

    assert [t["title"] for t in created["topics"]] == ["Variables", "Conditionals", "Loops"]
    assert client.get("/api/profile").json() == created
    assert client.get("/api/auth/me").json()["has_profile"] is True


def test_second_profile_is_a_conflict(client: TestClient) -> None:
    signup(client)
    create_profile(client)

    response = client.put("/api/profile", json={"subject": "Rust", "goals": "Systems programming"})

    assert response.status_code == 409
    assert "Start over" in response.json()["detail"]


@pytest.mark.parametrize("body", [{"subject": "P", "goals": "Automate"}, {"subject": "Python", "goals": "x"},
                                  {"subject": "Python"}, {"subject": "  ", "goals": "Automate things"}])
def test_profile_input_is_validated(client: TestClient, body: dict[str, str]) -> None:
    signup(client)
    assert client.put("/api/profile", json=body).status_code == 422


def test_profile_returns_503_when_model_unavailable(client: TestClient, fake_model: FakeTutorModel) -> None:
    signup(client)
    fake_model.failures["draft_syllabus"] = LLMUnavailableError(
        "The tutor model is unavailable. Check that Ollama is running and the model 'qwen3:4b' is pulled."
    )

    response = client.put("/api/profile", json={"subject": "Python", "goals": "Automate small tasks"})

    assert response.status_code == 503
    assert response.json()["code"] == "llm_unavailable"
    assert "Check that Ollama is running" in response.json()["detail"]
    assert client.get("/api/profile").status_code == 404


def test_profile_returns_502_on_invalid_model_output(client: TestClient, fake_model: FakeTutorModel) -> None:
    signup(client)
    fake_model.failures["draft_syllabus"] = LLMOutputError("The tutor model returned an invalid response.")

    assert client.put("/api/profile", json={"subject": "Python", "goals": "Automate"}).status_code == 502


def test_subject_and_goals_are_not_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    signup(client)
    client.put("/api/profile", json={"subject": "Marine biology", "goals": "Pass my reef exam"})

    assert "Marine biology" not in caplog.text and "reef exam" not in caplog.text
    assert '"operation": "draft_syllabus"' in caplog.text
```

`apps/api/tests/api/test_progress.py`:

```python
from conftest import create_profile, signup
from fastapi.testclient import TestClient


def test_progress_needs_a_profile(client: TestClient) -> None:
    signup(client)
    assert client.get("/api/progress").status_code == 404


def test_new_learner_progress(client: TestClient) -> None:
    signup(client)
    profile = create_profile(client)

    progress = client.get("/api/progress").json()

    assert progress["subject"] == "Python"
    assert (progress["mastered_count"], progress["total_topics"]) == (0, 3)
    assert progress["recommendation"] == {
        "topic_id": profile["topics"][0]["id"], "title": "Variables", "reason": "new",
    }
    first = progress["topics"][0]
    assert (first["attempts"], first["review_due"], first["misconceptions"]) == (0, False, [])


def test_reset_progress_keeps_the_profile(client: TestClient) -> None:
    signup(client)
    create_profile(client)
    client.post("/api/sessions")

    assert client.delete("/api/progress").status_code == 204

    assert client.get("/api/profile").status_code == 200
    assert client.get("/api/progress").json()["mastered_count"] == 0


def test_start_over_removes_the_profile(client: TestClient) -> None:
    signup(client)
    create_profile(client)

    assert client.delete("/api/progress", params={"scope": "all"}).status_code == 204

    assert client.get("/api/profile").status_code == 404
    assert client.get("/api/auth/me").json()["has_profile"] is False
    create_profile(client)


def test_reset_scope_is_validated(client: TestClient) -> None:
    signup(client)
    assert client.delete("/api/progress", params={"scope": "everything"}).status_code == 422
```

`test_reset_progress_keeps_the_profile` calls `POST /api/sessions`, which Task 16 adds. Until Task 16 it returns 404 and the test still passes, because the reset does not depend on it. Task 16 re-runs this file.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/api/test_profile.py tests/api/test_progress.py -v`
Expected: FAIL with 404 / 405 responses on `/api/profile` and `/api/progress`.

- [ ] **Step 3: Implement**

Append to `apps/api/src/study_tutor/api/models.py`:

```python
from typing import Self

from study_tutor.db.profiles import Profile
from study_tutor.tutor.schemas import TopicReason


class ProfileIn(BaseModel):
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    goals: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class TopicOut(OutputModel):
    id: str
    position: int
    title: str
    summary: str


class ProfileOut(OutputModel):
    subject: str
    goals: str
    topics: list[TopicOut]

    @classmethod
    def from_profile(cls, profile: Profile) -> Self:
        return cls(
            subject=profile.subject,
            goals=profile.goals,
            topics=[TopicOut(id=t.id, position=t.position, title=t.title, summary=t.summary) for t in profile.topics],
        )


class TopicProgressOut(OutputModel):
    topic_id: str
    position: int
    title: str
    summary: str
    attempts: int
    last_score: float | None
    best_score: float | None
    mastered: bool
    due_at: str | None
    last_studied_at: str | None
    review_due: bool
    misconceptions: list[str]


class RecommendationOut(OutputModel):
    topic_id: str
    title: str
    reason: TopicReason


class ProgressOut(OutputModel):
    subject: str
    topics: list[TopicProgressOut]
    recommendation: RecommendationOut | None
    mastered_count: int
    total_topics: int
```

Move the new imports to the top of `models.py` so ruff's import sorting passes.

`apps/api/src/study_tutor/api/routes/profile.py`:

```python
from fastapi import APIRouter

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import ProfileIn, ProfileOut
from study_tutor.errors import ConflictError, NotFoundError
from study_tutor.metrics import track

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.put("", response_model=ProfileOut, operation_id="createProfile")
async def create_profile(body: ProfileIn, learner: CurrentLearner, services: ServicesDep) -> ProfileOut:
    if await services.profiles.get(learner.id) is not None:
        raise ConflictError("You already have a study profile. Start over from Settings to change subject.")
    async with track("draft_syllabus", learner_id=learner.id):
        syllabus = await services.model.draft_syllabus(body.subject, body.goals)
    profile = await services.profiles.create(
        learner.id, body.subject, body.goals, [(t.title, t.summary) for t in syllabus.topics]
    )
    return ProfileOut.from_profile(profile)


@router.get("", response_model=ProfileOut, operation_id="getProfile")
async def get_profile(learner: CurrentLearner, services: ServicesDep) -> ProfileOut:
    profile = await services.profiles.get(learner.id)
    if profile is None:
        raise NotFoundError("You have not created a study profile yet.")
    return ProfileOut.from_profile(profile)
```

`apps/api/src/study_tutor/api/routes/progress.py`:

```python
from datetime import datetime
from typing import Literal

from fastapi import APIRouter

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import ProgressOut, RecommendationOut, TopicProgressOut
from study_tutor.clock import from_iso
from study_tutor.db.progress import TopicProgress
from study_tutor.errors import NotFoundError
from study_tutor.tutor.recommend import recommend_next, status_from_progress

router = APIRouter(prefix="/api/progress", tags=["progress"])


def _topic_out(topic: TopicProgress, now: datetime) -> TopicProgressOut:
    return TopicProgressOut(
        topic_id=topic.topic_id,
        position=topic.position,
        title=topic.title,
        summary=topic.summary,
        attempts=topic.attempts,
        last_score=topic.last_score,
        best_score=topic.best_score,
        mastered=topic.mastered,
        due_at=topic.due_at,
        last_studied_at=topic.last_studied_at,
        review_due=topic.attempts > 0 and topic.due_at is not None and from_iso(topic.due_at) <= now,
        misconceptions=list(topic.misconceptions),
    )


@router.get("", response_model=ProgressOut, operation_id="getProgress")
async def get_progress(learner: CurrentLearner, services: ServicesDep) -> ProgressOut:
    profile = await services.profiles.get(learner.id)
    if profile is None:
        raise NotFoundError("You have not created a study profile yet.")
    topics = await services.progress.list_topics(learner.id)
    now = services.clock()
    recommendation = recommend_next([status_from_progress(t) for t in topics], now)
    titles = {t.topic_id: t.title for t in topics}
    return ProgressOut(
        subject=profile.subject,
        topics=[_topic_out(t, now) for t in topics],
        recommendation=RecommendationOut(
            topic_id=recommendation.topic_id, title=titles[recommendation.topic_id], reason=recommendation.reason
        )
        if recommendation
        else None,
        mastered_count=sum(t.mastered for t in topics),
        total_topics=len(topics),
    )


@router.delete("", status_code=204, operation_id="resetProgress")
async def reset_progress(
    learner: CurrentLearner, services: ServicesDep, scope: Literal["progress", "all"] = "progress"
) -> None:
    await services.tutor.delete_threads(learner.id)
    await services.sessions.delete_all(learner.id)
    await services.progress.reset(learner.id)
    if scope == "all":
        await services.profiles.delete(learner.id)
```

In `app.py`:

```python
from study_tutor.api.routes import auth, health, profile, progress

ROUTERS = [health.router, auth.router, profile.router, progress.router]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/api -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/api apps/api/tests
git commit -m "feat(api): profile creation with drafted syllabus, progress and reset"
```

---

### Task 16: Study session endpoints (SSE), account deletion, isolation and restart

**Files:**
- Create: `apps/api/src/study_tutor/api/routes/sessions.py`
- Create: `apps/api/src/study_tutor/api/routes/account.py`
- Modify: `apps/api/src/study_tutor/api/models.py` (`SessionStartOut`, `DeleteAccountIn`)
- Modify: `apps/api/src/study_tutor/api/app.py` (add routers)
- Create: `apps/api/tests/sse.py`
- Test: `apps/api/tests/api/test_sessions.py`, `apps/api/tests/api/test_account.py`, `apps/api/tests/api/test_isolation.py`, `apps/api/tests/api/test_restart.py`

**Interfaces:**
- Consumes: `TutorService` (Task 12), `AdvanceCommand` (Task 6), `TutorEvent`/`TutorEventModel` (Task 10), `SessionView` (Task 12), `verify_password`, cookie helpers.
- Produces:
  - Routes: `POST /api/sessions` (`startSession` → `SessionStartOut{session_id, resumed}`), `GET /api/sessions/{session_id}` (`getSession` → `SessionView`), `POST /api/sessions/{session_id}/advance` (`advanceSession`, body `AdvanceCommand`, `text/event-stream` of `TutorEvent` JSON in `data:` lines; validation errors are returned as JSON before the stream starts), `DELETE /api/account` (`deleteAccount`, body `{password}`, 204; wrong password → 422 `invalid_input`).
  - Test helper `tests/sse.py: parse_sse(body: str) -> list[dict[str, Any]]`.

- [ ] **Step 1: Write the failing tests**

`apps/api/tests/sse.py`:

```python
import json
from typing import Any


def parse_sse(body: str) -> list[dict[str, Any]]:
    """Decode `data:` lines of a text/event-stream body. Comments (keep-alives) are ignored."""
    events = []
    for block in body.strip().split("\n\n"):
        data = [line.removeprefix("data:").strip() for line in block.splitlines() if line.startswith("data:")]
        if data:
            events.append(json.loads("\n".join(data)))
    return events
```

`apps/api/tests/api/test_sessions.py`:

```python
from typing import Any

from conftest import create_profile, signup
from fastapi.testclient import TestClient
from sse import parse_sse

from study_tutor.errors import LLMUnavailableError
from study_tutor.llm.fake import FakeTutorModel


def advance(client: TestClient, session_id: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    response = client.post(f"/api/sessions/{session_id}/advance", json=body)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return parse_sse(response.text)


def start(client: TestClient) -> str:
    signup(client)
    create_profile(client)
    response = client.post("/api/sessions")
    assert response.status_code == 200
    assert response.json()["resumed"] is False
    return str(response.json()["session_id"])


def test_full_topic_over_http(client: TestClient, fake_model: FakeTutorModel) -> None:
    session_id = start(client)

    events = advance(client, session_id, {"kind": "start"})
    assert events[0]["event"] == "topic_started"
    assert events[-1]["event"] == "question" and events[-1]["index"] == 0

    view = client.get(f"/api/sessions/{session_id}").json()
    assert view["prompt"]["index"] == 0 and view["lesson"] and view["needs_start"] is False

    for index, mcq in enumerate(fake_model.course.quiz.mcq):
        events = advance(client, session_id, {"kind": "answer",
                                              "answer": {"kind": "mcq", "selected_index": mcq.correct_index}})
        assert events[0]["event"] == "feedback" and events[0]["feedback"]["question_index"] == index
    events = advance(client, session_id, {"kind": "answer", "answer": {"kind": "short", "text": "correct"}})
    assert [e["event"] for e in events] == ["feedback", "topic_complete", "decision"]

    events = advance(client, session_id, {"kind": "decision", "action": "finish"})
    assert events == [{"event": "session_finished", "reason": "learner_finished"}]

    progress = client.get("/api/progress").json()
    assert progress["topics"][0]["attempts"] == 1 and progress["mastered_count"] == 1
    assert client.post("/api/sessions").json()["session_id"] != session_id


def test_resume_returns_the_active_session(client: TestClient) -> None:
    session_id = start(client)
    again = client.post("/api/sessions").json()
    assert again == {"session_id": session_id, "resumed": True}


def test_out_of_turn_commands_are_json_conflicts(client: TestClient) -> None:
    session_id = start(client)

    response = client.post(f"/api/sessions/{session_id}/advance",
                           json={"kind": "decision", "action": "continue"})

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/json")


def test_invalid_answers_are_rejected(client: TestClient) -> None:
    session_id = start(client)
    advance(client, session_id, {"kind": "start"})

    bad_index = client.post(f"/api/sessions/{session_id}/advance",
                            json={"kind": "answer", "answer": {"kind": "mcq", "selected_index": 9}})
    empty_text = client.post(f"/api/sessions/{session_id}/advance",
                             json={"kind": "answer", "answer": {"kind": "short", "text": "   "}})

    assert bad_index.status_code == empty_text.status_code == 422


def test_model_failure_streams_an_error_event(client: TestClient, fake_model: FakeTutorModel) -> None:
    session_id = start(client)
    fake_model.failures["stream_lesson"] = LLMUnavailableError("Check that Ollama is running.")

    events = advance(client, session_id, {"kind": "start"})

    assert events[-1] == {"event": "error", "code": "llm_unavailable", "detail": "Check that Ollama is running."}
    fake_model.failures.clear()
    assert advance(client, session_id, {"kind": "start"})[-1]["event"] == "question"


def test_unknown_session_is_404(client: TestClient) -> None:
    start(client)
    assert client.get("/api/sessions/does-not-exist").status_code == 404
```

`apps/api/tests/api/test_account.py`:

```python
from conftest import PASSWORD, create_profile, signup
from fastapi.testclient import TestClient


def test_delete_account_requires_the_password(client: TestClient) -> None:
    signup(client)

    response = client.request("DELETE", "/api/account", json={"password": "wrong horse"})

    assert response.status_code == 422
    assert response.json() == {"detail": "Password is incorrect.", "code": "invalid_input"}
    assert client.get("/api/auth/me").status_code == 200


def test_delete_account_removes_everything(client: TestClient) -> None:
    signup(client)
    create_profile(client)
    session_id = client.post("/api/sessions").json()["session_id"]
    client.post(f"/api/sessions/{session_id}/advance", json={"kind": "start"})

    assert client.request("DELETE", "/api/account", json={"password": PASSWORD}).status_code == 204

    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "ada", "password": PASSWORD}).status_code == 401
    signup(client)  # the username is free again
    assert client.get("/api/profile").status_code == 404
```

`apps/api/tests/api/test_isolation.py`:

```python
from conftest import PASSWORD, create_profile, login, signup
from fastapi.testclient import TestClient


def test_learners_cannot_access_each_other(client: TestClient) -> None:
    signup(client, "ada")
    create_profile(client)
    ada_session = client.post("/api/sessions").json()["session_id"]
    client.post(f"/api/sessions/{ada_session}/advance", json={"kind": "start"})

    signup(client, "bob")
    assert client.get(f"/api/sessions/{ada_session}").status_code == 404
    assert client.post(f"/api/sessions/{ada_session}/advance", json={"kind": "start"}).status_code == 404
    assert client.get("/api/profile").status_code == 404
    assert client.get("/api/progress").status_code == 404

    create_profile(client)
    bob_session = client.post("/api/sessions").json()["session_id"]
    assert bob_session != ada_session
    assert all(t["attempts"] == 0 for t in client.get("/api/progress").json()["topics"])

    client.delete("/api/progress", params={"scope": "all"})
    login(client, "ada")
    assert client.get(f"/api/sessions/{ada_session}").json()["prompt"]["event"] == "question"


def test_deleted_account_cookie_is_rejected(client: TestClient) -> None:
    signup(client)
    token = client.cookies.get("tutor_session")
    assert token
    client.request("DELETE", "/api/account", json={"password": PASSWORD})
    client.cookies.clear()

    response = client.get("/api/auth/me", headers={"Cookie": f"tutor_session={token}"})

    assert response.status_code == 401
```

`apps/api/tests/api/test_restart.py`:

```python
from conftest import FixedClock, create_profile, login, signup
from fastapi.testclient import TestClient
from sse import parse_sse

from study_tutor.api.app import create_app
from study_tutor.config import Settings
from study_tutor.llm.fake import FakeCourse, FakeTutorModel


def test_restart_preserves_pending_question(settings: Settings, clock: FixedClock, tiny_course: FakeCourse) -> None:
    first_mcq = tiny_course.quiz.mcq[0]
    with TestClient(create_app(settings, model=FakeTutorModel(tiny_course), clock=clock)) as client:
        signup(client)
        create_profile(client)
        session_id = client.post("/api/sessions").json()["session_id"]
        client.post(f"/api/sessions/{session_id}/advance", json={"kind": "start"})
        client.post(f"/api/sessions/{session_id}/advance",
                    json={"kind": "answer", "answer": {"kind": "mcq", "selected_index": first_mcq.correct_index}})
        before = client.get(f"/api/sessions/{session_id}").json()

    with TestClient(create_app(settings, model=FakeTutorModel(tiny_course), clock=clock)) as client:
        login(client)
        after = client.get(f"/api/sessions/{session_id}").json()
        response = client.post(f"/api/sessions/{session_id}/advance",
                               json={"kind": "answer", "answer": {"kind": "mcq", "selected_index": 1}})

    assert after == before
    assert after["prompt"]["index"] == 1 and len(after["feedback"]) == 1
    assert parse_sse(response.text)[0]["event"] == "feedback"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/api -v`
Expected: the new tests FAIL with 404/405 (routes missing).

- [ ] **Step 3: Implement**

Append to `apps/api/src/study_tutor/api/models.py`:

```python
class SessionStartOut(OutputModel):
    session_id: str
    resumed: bool


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=72)
```

`apps/api/src/study_tutor/api/routes/sessions.py`:

```python
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from contextlib import aclosing
from typing import Annotated, cast

from fastapi import APIRouter, Body, Depends
from fastapi.sse import EventSourceResponse

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import SessionStartOut
from study_tutor.tutor.events import TutorEvent, TutorEventModel
from study_tutor.tutor.schemas import AdvanceCommand
from study_tutor.tutor.service import SessionView

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=SessionStartOut, operation_id="startSession")
async def start_session(learner: CurrentLearner, services: ServicesDep) -> SessionStartOut:
    session, resumed = await services.tutor.start_or_resume(learner.id)
    return SessionStartOut(session_id=session.id, resumed=resumed)


@router.get("/{session_id}", response_model=SessionView, operation_id="getSession")
async def get_session(session_id: str, learner: CurrentLearner, services: ServicesDep) -> SessionView:
    return await services.tutor.view(learner.id, session_id)


async def prepare_advance(
    session_id: str,
    command: Annotated[AdvanceCommand, Body()],
    learner: CurrentLearner,
    services: ServicesDep,
) -> AsyncIterator[TutorEventModel]:
    """Runs as a dependency so validation and conflicts become JSON errors before streaming starts."""
    return await services.tutor.advance(learner.id, session_id, command)


@router.post("/{session_id}/advance", response_class=EventSourceResponse, operation_id="advanceSession")
async def advance_session(
    events: Annotated[AsyncIterator[TutorEventModel], Depends(prepare_advance)],
) -> AsyncIterable[TutorEvent]:
    # aclosing() runs the service's finally (which releases the session lock) promptly on disconnect.
    async with aclosing(cast(AsyncGenerator[TutorEventModel], events)) as stream:
        async for event in stream:
            yield event
```

`apps/api/src/study_tutor/api/routes/account.py`:

```python
from fastapi import APIRouter, Response
from starlette.concurrency import run_in_threadpool

from study_tutor.api.cookies import clear_session_cookie
from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import DeleteAccountIn
from study_tutor.auth.passwords import verify_password
from study_tutor.errors import InvalidInputError

router = APIRouter(prefix="/api/account", tags=["account"])


@router.delete("", status_code=204, operation_id="deleteAccount")
async def delete_account(
    body: DeleteAccountIn, response: Response, learner: CurrentLearner, services: ServicesDep
) -> None:
    if not await run_in_threadpool(verify_password, body.password, learner.password_hash):
        raise InvalidInputError("Password is incorrect.")
    await services.tutor.delete_threads(learner.id)
    await services.learners.delete(learner.id)
    clear_session_cookie(response, services.settings)
```

In `app.py`:

```python
from study_tutor.api.routes import account, auth, health, profile, progress, sessions

ROUTERS = [health.router, auth.router, profile.router, progress.router, sessions.router, account.router]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest -v && uv run mypy src && uv run ruff check . && uv run ruff format --check .`
Expected: all tests PASS, and mypy and ruff are clean.

- [ ] **Step 5: Manual SSE check against the dev server (optional)**

Start `make dev-api` in one terminal and Ollama in another. Then run:

```bash
curl -s -c /tmp/c -H 'content-type: application/json' -d '{"username":"demo","password":"correct horse"}' localhost:8000/api/auth/register
curl -s -b /tmp/c -X PUT -H 'content-type: application/json' -d '{"subject":"Python","goals":"Automate spreadsheets"}' localhost:8000/api/profile
SID=$(curl -s -b /tmp/c -X POST localhost:8000/api/sessions | python3 -c 'import json,sys;print(json.load(sys.stdin)["session_id"])')
curl -N -b /tmp/c -H 'content-type: application/json' -d '{"kind":"start"}' localhost:8000/api/sessions/$SID/advance
```

Expected: `data: {"event":"topic_started",…}`, then many `lesson_delta` lines arriving progressively, then a `question` event.

- [ ] **Step 6: Commit**

```bash
git add apps/api/src/study_tutor/api apps/api/tests
git commit -m "feat(api): SSE study sessions, account deletion, isolation and restart tests"
```

---

### Task 17: Generated API types and schema drift guard

**Files:**
- Modify: `packages/api-types/openapi.json`, `packages/api-types/src/schema.d.ts` (generated)
- Test: `apps/api/tests/api/test_openapi.py`

**Interfaces:**
- Consumes: `study_tutor.openapi.build_schema()` (Task 1; `create_app(settings)` still matches its call).
- Produces: TypeScript types for every API schema under `components["schemas"]`, including `LearnerOut`, `ProfileOut`, `ProgressOut`, `SessionView`, `SessionStartOut`, `ErrorOut`, every `*Event`, `StartCommand`, `AnswerCommand`, `DecisionCommand`, `MCAnswer`, `ShortAnswer`, `AnswerFeedback`, `MCQuestionPublic`, `ShortAnswerQuestionPublic`, `TopicPublic`, `SourceRef`. A test fails whenever the committed `openapi.json` is stale.

- [ ] **Step 1: Write the failing test**

`apps/api/tests/api/test_openapi.py`:

```python
import json
from pathlib import Path

from study_tutor.openapi import build_schema

COMMITTED = Path(__file__).parents[4] / "packages" / "api-types" / "openapi.json"
EVENTS = ["TopicStartedEvent", "LessonDeltaEvent", "QuestionEvent", "FeedbackEvent",
          "TopicCompleteEvent", "DecisionEvent", "SessionFinishedEvent", "ErrorEvent"]


def test_operation_ids_are_stable() -> None:
    schema = build_schema()
    operations = {op["operationId"] for path in schema["paths"].values() for op in path.values()}
    assert {
        "getHealth", "register", "login", "logout", "getMe", "createProfile", "getProfile", "getProgress",
        "resetProgress", "startSession", "getSession", "advanceSession", "deleteAccount",
    } <= operations


def test_event_discriminators_are_required() -> None:
    schemas = build_schema()["components"]["schemas"]
    for name in EVENTS:
        assert "event" in schemas[name]["required"], name
    assert "ErrorOut" in schemas


def test_committed_schema_is_up_to_date() -> None:
    assert json.loads(COMMITTED.read_text()) == build_schema(), "Run `make api-types` and commit the result."
```

- [ ] **Step 2: Run tests to verify the drift test fails**

Run: `cd apps/api && uv run pytest tests/api/test_openapi.py -v`
Expected: `test_committed_schema_is_up_to_date` FAILS (the committed file only has `/api/health`). The other two pass.

- [ ] **Step 3: Regenerate types**

Run: `make api-types` (from the repo root)
Expected: `packages/api-types/src/schema.d.ts` now contains `"/api/sessions/{session_id}/advance"` and `QuestionEvent: {`.

- [ ] **Step 4: Run tests and frontend typecheck**

Run: `cd apps/api && uv run pytest tests/api/test_openapi.py -v && cd ../.. && pnpm typecheck`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add packages/api-types apps/api/tests/api/test_openapi.py
git commit -m "build: regenerate API types and guard against schema drift"
```
