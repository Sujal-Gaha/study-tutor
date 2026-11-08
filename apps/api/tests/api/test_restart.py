from conftest import FixedClock, create_profile, login, signup
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from sse import parse_sse

from study_tutor.api.app import create_app
from study_tutor.config import Settings
from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.llm.fake import FakeCourse, FakeTutorModel


def test_restart_preserves_pending_question(
    settings: Settings, clock: FixedClock, tiny_course: FakeCourse
) -> None:
    def materials() -> ChromaMaterialStore:
        return ChromaMaterialStore(settings.chroma_path, DeterministicFakeEmbedding(size=32))

    first_mcq = tiny_course.quiz.mcq[0]
    with TestClient(
        create_app(settings, model=FakeTutorModel(tiny_course), clock=clock, materials=materials())
    ) as client:
        signup(client)
        create_profile(client)
        session_id = client.post("/api/sessions").json()["session_id"]
        client.post(f"/api/sessions/{session_id}/advance", json={"kind": "start"})
        client.post(
            f"/api/sessions/{session_id}/advance",
            json={
                "kind": "answer",
                "question_index": 0,
                "answer": {"kind": "mcq", "selected_index": first_mcq.correct_index},
            },
        )
        before = client.get(f"/api/sessions/{session_id}").json()

    with TestClient(
        create_app(settings, model=FakeTutorModel(tiny_course), clock=clock, materials=materials())
    ) as client:
        login(client)
        after = client.get(f"/api/sessions/{session_id}").json()
        response = client.post(
            f"/api/sessions/{session_id}/advance",
            json={"kind": "answer", "question_index": 1, "answer": {"kind": "mcq", "selected_index": 1}},
        )

    assert after == before
    assert after["prompt"]["index"] == 1 and len(after["feedback"]) == 1
    assert parse_sse(response.text)[0]["event"] == "feedback"
