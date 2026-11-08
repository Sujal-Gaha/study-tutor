import json
from collections.abc import Iterator
from typing import Any

from conftest import signup
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Message

from study_tutor.api.app import create_app
from study_tutor.api.upload_limit import MULTIPART_OVERHEAD, UploadLimitMiddleware
from study_tutor.config import Settings
from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.llm.fake import FakeTutorModel

LIMIT = 1024 * 1024 + MULTIPART_OVERHEAD


async def drive(
    middleware: UploadLimitMiddleware, *, headers: list[tuple[bytes, bytes]], chunks: list[bytes]
) -> tuple[list[Message], int]:
    """Runs one POST /api/documents through the middleware; returns what it sent and how often it read."""
    sent: list[Message] = []
    reads = 0
    pending = iter(chunks)

    async def receive() -> Message:
        nonlocal reads
        reads += 1
        chunk = next(pending, None)
        if chunk is None:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message: Message) -> None:
        sent.append(message)

    scope: Any = {"type": "http", "method": "POST", "path": "/api/documents", "headers": headers}
    await middleware(scope, receive, send)
    return sent, reads


def middleware_around(app_calls: list[int]) -> UploadLimitMiddleware:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        app_calls.append(1)
        while (await receive())["type"] == "http.request":
            pass
        await send({"type": "http.response.start", "status": 201, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    return UploadLimitMiddleware(app, max_upload_mb=1)


async def test_declared_length_over_the_limit_is_refused_without_reading_the_body() -> None:
    app_calls: list[int] = []

    sent, reads = await drive(
        middleware_around(app_calls), headers=[(b"content-length", str(LIMIT + 1).encode())], chunks=[b"x"]
    )

    assert (reads, app_calls) == (0, [])
    assert sent[0]["status"] == 413
    assert json.loads(sent[1]["body"]) == {
        "detail": "Files must be 1 MB or smaller.",
        "code": "payload_too_large",
    }


async def test_a_chunked_body_over_the_limit_is_cut_off() -> None:
    app_calls: list[int] = []
    chunk = b"x" * 256 * 1024

    sent, reads = await drive(middleware_around(app_calls), headers=[], chunks=[chunk] * 100)

    assert [m["status"] for m in sent if m["type"] == "http.response.start"] == [413]
    assert reads < 10  # it stopped reading shortly after the limit instead of consuming everything


async def test_a_body_within_the_limit_reaches_the_app() -> None:
    app_calls: list[int] = []

    sent, _ = await drive(
        middleware_around(app_calls),
        headers=[(b"content-length", b"1000")],
        chunks=[b"x" * 1000],
    )

    assert app_calls == [1] and sent[0]["status"] == 201


async def test_other_routes_are_not_limited() -> None:
    app_calls: list[int] = []
    sent: list[Message] = []

    bodies = iter([b"x" * (LIMIT * 2)])

    async def receive() -> Message:
        body = next(bodies, None)
        if body is None:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    scope: Any = {
        "type": "http",
        "method": "POST",
        "path": "/api/sessions",
        "headers": [(b"content-length", str(LIMIT * 2).encode())],
    }
    await middleware_around(app_calls)(scope, receive, send)

    assert app_calls == [1]


def small_limit_client(
    settings: Settings, fake_model: FakeTutorModel, materials: ChromaMaterialStore
) -> Iterator[TestClient]:
    app: FastAPI = create_app(
        settings.model_copy(update={"max_upload_mb": 1}), model=fake_model, materials=materials
    )
    with TestClient(app) as client:
        yield client


def test_oversized_upload_is_refused_before_authentication(
    settings: Settings, fake_model: FakeTutorModel, materials: ChromaMaterialStore
) -> None:
    for client in small_limit_client(settings, fake_model, materials):
        response = client.post("/api/documents", files={"file": ("a.txt", b"x" * LIMIT, "text/plain")})

        assert response.status_code == 413
        assert response.json() == {"detail": "Files must be 1 MB or smaller.", "code": "payload_too_large"}


def test_chunked_oversized_upload_over_http_is_refused(
    settings: Settings, fake_model: FakeTutorModel, materials: ChromaMaterialStore
) -> None:
    def body() -> Iterator[bytes]:
        for _ in range(8):
            yield b"x" * 256 * 1024

    for client in small_limit_client(settings, fake_model, materials):
        signup(client)
        response = client.post(
            "/api/documents",
            content=body(),
            headers={"content-type": "multipart/form-data; boundary=x"},
        )

        assert response.status_code == 413 and response.json()["code"] == "payload_too_large"


def test_a_normal_upload_still_works_with_a_small_limit(
    settings: Settings, fake_model: FakeTutorModel, materials: ChromaMaterialStore
) -> None:
    for client in small_limit_client(settings, fake_model, materials):
        signup(client)
        response = client.post(
            "/api/documents", files={"file": ("a.md", b"A variable names a value.", "text/markdown")}
        )

        assert response.status_code == 201
