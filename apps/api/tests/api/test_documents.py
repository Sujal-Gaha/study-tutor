import asyncio

import httpx
from conftest import PASSWORD, create_profile, signup
from fastapi.testclient import TestClient
from sse import parse_sse

from study_tutor.api.app import create_app
from study_tutor.config import Settings
from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.llm.fake import FakeTutorModel


def upload(
    client: TestClient, name: str, data: bytes, content_type: str = "text/markdown"
) -> dict[str, object]:
    response = client.post("/api/documents", files={"file": (name, data, content_type)})
    assert response.status_code == 201, response.text
    return dict(response.json())


def test_upload_list_and_delete(client: TestClient) -> None:
    signup(client)
    created = upload(client, "notes.md", b"# Variables\n\nA variable names a value.")

    assert created["filename"] == "notes.md" and created["chunk_count"] == 1
    assert client.get("/api/documents").json() == [created]

    assert client.delete(f"/api/documents/{created['id']}").status_code == 204
    assert client.get("/api/documents").json() == []


def test_uploads_ground_new_lessons(client: TestClient, fake_model: FakeTutorModel) -> None:
    signup(client)
    create_profile(client)
    upload(client, "notes.md", b"A variable names a value.")
    session_id = client.post("/api/sessions").json()["session_id"]

    events = parse_sse(client.post(f"/api/sessions/{session_id}/advance", json={"kind": "start"}).text)

    assert events[0]["sources"][0]["filename"] == "notes.md"
    assert fake_model.lesson_requests[-1].sources[0].text == "A variable names a value."


def test_rejects_bad_uploads(client: TestClient) -> None:
    signup(client)
    unsupported = client.post("/api/documents", files={"file": ("a.docx", b"PK", "application/octet-stream")})
    empty = client.post("/api/documents", files={"file": ("a.md", b"   ", "text/markdown")})
    too_big = client.post(
        "/api/documents", files={"file": ("a.txt", b"x" * (5 * 1024 * 1024 + 1), "text/plain")}
    )

    assert [r.status_code for r in (unsupported, empty, too_big)] == [422, 422, 413]
    assert too_big.json()["code"] == "payload_too_large"
    assert "5 MB" in too_big.json()["detail"]
    assert client.get("/api/documents").json() == []


def test_documents_are_private(client: TestClient) -> None:
    signup(client, "ada")
    doc = upload(client, "ada.md", b"Ada's private notes.")

    signup(client, "bob")
    assert client.get("/api/documents").json() == []
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 404


def test_account_deletion_removes_material(client: TestClient, materials: ChromaMaterialStore) -> None:
    learner = signup(client)
    upload(client, "notes.md", b"Some notes.")

    client.request("DELETE", "/api/account", json={"password": PASSWORD})

    assert asyncio.run(materials.search(str(learner["id"]), "notes", k=3)) == []


def test_embedding_client_has_a_timeout(settings: Settings, fake_model: FakeTutorModel) -> None:
    # Without it a stalled Ollama hangs uploads and lesson retrieval forever.
    with TestClient(create_app(settings, model=fake_model)) as client:
        embeddings = client.app.state.services.materials._embeddings  # type: ignore[attr-defined]
        assert embeddings._async_client._client.timeout == httpx.Timeout(settings.embedding_timeout_seconds)
