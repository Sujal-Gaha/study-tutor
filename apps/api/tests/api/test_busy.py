"""Reset and account deletion are refused while a study request is running."""

from collections.abc import AsyncIterator

import pytest
from conftest import PASSWORD
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from study_tutor.tutor.schemas import StartCommand


@pytest.fixture
async def http(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client


async def start_session(http: AsyncClient) -> tuple[str, str]:
    registered = await http.post("/api/auth/register", json={"username": "ada", "password": PASSWORD})
    await http.put("/api/profile", json={"subject": "Python", "goals": "Automate small tasks"})
    session_id = (await http.post("/api/sessions")).json()["session_id"]
    return registered.json()["id"], str(session_id)


async def test_reset_is_refused_while_a_session_is_running(app: FastAPI, http: AsyncClient) -> None:
    learner_id, session_id = await start_session(http)
    running = await app.state.services.tutor.advance(learner_id, session_id, StartCommand())

    for params in ({}, {"scope": "all"}):
        response = await http.delete("/api/progress", params=params)
        assert response.status_code == 409 and response.json()["code"] == "conflict"
        assert "still running" in response.json()["detail"]
    assert (await http.get("/api/profile")).status_code == 200

    events = [event async for event in running]

    assert events[-1].event == "question"
    assert (await http.delete("/api/progress")).status_code == 204


async def test_account_deletion_is_refused_while_a_session_is_running(
    app: FastAPI, http: AsyncClient
) -> None:
    learner_id, session_id = await start_session(http)
    running = await app.state.services.tutor.advance(learner_id, session_id, StartCommand())

    response = await http.request("DELETE", "/api/account", json={"password": PASSWORD})

    assert response.status_code == 409 and response.json()["code"] == "conflict"
    assert (await http.get("/api/auth/me")).status_code == 200
    await running.aclose()
    assert (await http.request("DELETE", "/api/account", json={"password": PASSWORD})).status_code == 204
