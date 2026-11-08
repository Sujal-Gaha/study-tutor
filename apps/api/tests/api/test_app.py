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
    settings: Settings, fake_model: FakeTutorModel, clock: FixedClock
) -> None:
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
