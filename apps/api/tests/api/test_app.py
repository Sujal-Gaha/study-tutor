import json
import logging

import pytest
from conftest import FixedClock
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel

from study_tutor.api.app import create_app
from study_tutor.config import Settings
from study_tutor.errors import ConflictError
from study_tutor.llm.fake import FakeTutorModel


def test_health(client: TestClient, settings: Settings) -> None:
    response = client.get("/api/health")
    assert response.json() == {"status": "ok", "model": settings.ollama_model}


def test_app_errors_use_the_error_envelope(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock
) -> None:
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


def test_unexpected_errors_hide_details(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor")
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
    assert "secret internals" not in caplog.text


def test_requests_are_logged_by_route_template(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="study_tutor.http")

    client.get("/api/health?token=abc")

    entry = json.loads(caplog.records[-1].getMessage())
    assert entry["method"] == "GET" and entry["route"] == "/api/health" and entry["status"] == 200
    assert "abc" not in caplog.text


def test_crashing_requests_are_still_logged(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock, caplog: pytest.LogCaptureFixture
) -> None:
    app = create_app(settings, model=fake_model, clock=clock)
    router = APIRouter()

    @router.get("/api/crash/{item_id}")
    async def crash(item_id: str) -> None:
        raise RuntimeError("secret internals")

    app.include_router(router)
    caplog.set_level(logging.INFO, logger="study_tutor.http")
    with TestClient(app, raise_server_exceptions=False) as client:
        client.get("/api/crash/42")

    http_lines = [r.getMessage() for r in caplog.records if r.name == "study_tutor.http"]
    assert len(http_lines) == 1
    entry = json.loads(http_lines[0])
    assert entry["method"] == "GET" and entry["route"] == "/api/crash/{item_id}" and entry["status"] == 500
    assert "42" not in http_lines[0]


class _Credentials(BaseModel):
    username: str
    password: str


def _app_with_credentials_route(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock
) -> TestClient:
    app = create_app(settings, model=fake_model, clock=clock)
    router = APIRouter()

    @router.post("/api/credentials")
    async def credentials(body: _Credentials) -> None:
        return None

    app.include_router(router)
    return TestClient(app)


def test_validation_errors_never_echo_input(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock
) -> None:
    with _app_with_credentials_route(settings, fake_model, clock) as client:
        response = client.post("/api/credentials", json={"username": "ada", "password": ["hunter2-secret"]})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"
    assert "hunter2-secret" not in response.text


def test_malformed_json_is_reported_against_the_request(
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock
) -> None:
    with _app_with_credentials_route(settings, fake_model, clock) as client:
        response = client.post(
            "/api/credentials",
            content='{"password": "hunter2-secret",',
            headers={"content-type": "application/json"},
        )

    assert response.status_code == 422
    assert response.json()["detail"].startswith("request:")
    assert "hunter2-secret" not in response.text


def test_unknown_routes_and_methods_use_the_error_shape(client: TestClient) -> None:
    missing = client.get("/api/nope")
    wrong_method = client.put("/api/health")

    assert missing.status_code == 404
    assert missing.json() == {"detail": "Not Found", "code": "not_found"}
    assert wrong_method.status_code == 405
    assert wrong_method.json() == {"detail": "Method Not Allowed", "code": "method_not_allowed"}
    assert "GET" in wrong_method.headers["allow"]
