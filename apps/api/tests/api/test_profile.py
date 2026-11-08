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


@pytest.mark.parametrize(
    "body",
    [
        {"subject": "P", "goals": "Automate"},
        {"subject": "Python", "goals": "x"},
        {"subject": "Python"},
        {"subject": "  ", "goals": "Automate things"},
    ],
)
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
