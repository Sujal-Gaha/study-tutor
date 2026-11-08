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
        "topic_id": profile["topics"][0]["id"],
        "title": "Variables",
        "reason": "new",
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
