import asyncio
import socket
import threading
from typing import Any

import httpx
import pytest
from conftest import PASSWORD, create_profile, signup
from documents.test_store import FixedEmbeddings
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_ollama import OllamaEmbeddings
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


def test_embedding_client_has_a_timeout(
    settings: Settings, fake_model: FakeTutorModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without it a stalled Ollama hangs uploads and lesson retrieval forever.
    built: list[OllamaEmbeddings] = []

    def build(**kwargs: Any) -> OllamaEmbeddings:
        built.append(OllamaEmbeddings(**kwargs))
        return built[-1]

    monkeypatch.setattr("study_tutor.api.app.OllamaEmbeddings", build)
    with TestClient(create_app(settings, model=fake_model)):
        pass

    assert [e.client_kwargs for e in built] == [{"timeout": settings.embedding_timeout_seconds}]


def test_stalled_embedding_server_fails_the_upload_after_the_timeout(
    settings: Settings, fake_model: FakeTutorModel
) -> None:
    outcome: dict[str, Any] = {}

    def upload_to(wired: Settings) -> None:
        with TestClient(create_app(wired, model=fake_model)) as client:
            signup(client)
            outcome["response"] = client.post(
                "/api/documents", files={"file": ("a.md", b"Some notes.", "text/markdown")}
            )
            outcome["documents"] = client.get("/api/documents").json()

    with socket.socket() as stalled:  # accepts connections into its backlog and never answers
        stalled.bind(("127.0.0.1", 0))
        stalled.listen()
        wired = settings.model_copy(
            update={
                "ollama_base_url": f"http://127.0.0.1:{stalled.getsockname()[1]}",
                "embedding_timeout_seconds": 0.3,
            }
        )
        # a daemon thread with a deadline turns a lost timeout into a failure instead of a hang
        worker = threading.Thread(target=upload_to, args=(wired,), daemon=True)
        worker.start()
        worker.join(timeout=10)
        # leaving the with block closes the socket, which also resets a stuck connection so the thread ends
        assert not worker.is_alive(), "upload still waiting on the stalled embedding server after 10s"

    response = outcome["response"]
    assert response.status_code == 503
    assert response.json()["code"] == "llm_unavailable"
    assert outcome["documents"] == []


class StalledEmbeddings(DeterministicFakeEmbedding):
    """Documents time out; queries still work so a leftover vector would be found."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise httpx.ReadTimeout("stalled")


def test_upload_that_times_out_embedding_leaves_no_document_or_vectors(
    settings: Settings, fake_model: FakeTutorModel
) -> None:
    stalled = ChromaMaterialStore(settings.chroma_path, StalledEmbeddings(size=32))
    with TestClient(create_app(settings, model=fake_model, materials=stalled)) as client:
        learner = signup(client)
        response = client.post("/api/documents", files={"file": ("a.md", b"Some notes.", "text/markdown")})
        documents = client.get("/api/documents").json()

    assert response.status_code == 503
    assert response.json()["code"] == "llm_unavailable"
    assert documents == []
    assert asyncio.run(stalled.search(str(learner["id"]), "notes", k=3)) == []


def _search_after_upload(
    settings: Settings, fake_model: FakeTutorModel, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    monkeypatch.setattr("study_tutor.api.app.OllamaEmbeddings", lambda **_: FixedEmbeddings())
    with TestClient(create_app(settings, model=fake_model)) as client:
        learner = signup(client)
        for name, text in (("near.md", b"near"), ("far.md", b"far")):
            upload(client, name, text)
        materials = client.app.state.services.materials  # type: ignore[attr-defined]
        found = asyncio.run(materials.search(str(learner["id"]), "query", k=5))
    return [chunk.text for chunk in found]


def test_retrieval_cutoff_setting_reaches_the_store(
    settings: Settings, fake_model: FakeTutorModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    # near is at cosine distance ~0.005 from the query and far at 1.0, so the default cutoff keeps near and drops far.
    assert settings.retrieval_max_distance == 0.45
    assert _search_after_upload(settings, fake_model, monkeypatch) == ["near"]


def test_retrieval_cutoff_follows_the_environment(
    settings: Settings, fake_model: FakeTutorModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TUTOR_RETRIEVAL_MAX_DISTANCE", "0.001")
    configured = Settings(
        _env_file=None,
        jwt_secret=settings.jwt_secret,
        database_path=settings.database_path,
        checkpoint_path=settings.checkpoint_path,
        chroma_path=settings.chroma_path,
    )

    assert configured.retrieval_max_distance == 0.001
    assert _search_after_upload(configured, fake_model, monkeypatch) == []  # tighter than near's ~0.005
