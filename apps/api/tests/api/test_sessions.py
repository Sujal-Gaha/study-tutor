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
        events = advance(
            client,
            session_id,
            {
                "kind": "answer",
                "question_index": index,
                "answer": {"kind": "mcq", "selected_index": mcq.correct_index},
            },
        )
        assert events[0]["event"] == "feedback" and events[0]["feedback"]["question_index"] == index
    events = advance(
        client,
        session_id,
        {"kind": "answer", "question_index": 2, "answer": {"kind": "short", "text": "correct"}},
    )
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

    response = client.post(
        f"/api/sessions/{session_id}/advance", json={"kind": "decision", "action": "continue"}
    )

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/json")


def test_invalid_answers_are_rejected(client: TestClient) -> None:
    session_id = start(client)
    advance(client, session_id, {"kind": "start"})

    bad_index = client.post(
        f"/api/sessions/{session_id}/advance",
        json={"kind": "answer", "question_index": 0, "answer": {"kind": "mcq", "selected_index": 9}},
    )
    empty_text = client.post(
        f"/api/sessions/{session_id}/advance",
        json={"kind": "answer", "question_index": 0, "answer": {"kind": "short", "text": "   "}},
    )

    assert bad_index.status_code == empty_text.status_code == 422


def test_a_stale_answer_is_a_conflict_and_is_not_graded(client: TestClient) -> None:
    session_id = start(client)
    advance(client, session_id, {"kind": "start"})
    answer = {"kind": "mcq", "selected_index": 0}
    advance(client, session_id, {"kind": "answer", "question_index": 0, "answer": answer})

    stale = client.post(
        f"/api/sessions/{session_id}/advance",
        json={"kind": "answer", "question_index": 0, "answer": answer},
    )
    missing = client.post(f"/api/sessions/{session_id}/advance", json={"kind": "answer", "answer": answer})

    assert stale.status_code == 409 and stale.json()["code"] == "conflict"
    assert missing.status_code == 422
    view = client.get(f"/api/sessions/{session_id}").json()
    assert len(view["feedback"]) == 1 and view["prompt"]["index"] == 1


def test_model_failure_streams_an_error_event(client: TestClient, fake_model: FakeTutorModel) -> None:
    session_id = start(client)
    fake_model.failures["stream_lesson"] = LLMUnavailableError("Check that Ollama is running.")

    events = advance(client, session_id, {"kind": "start"})

    assert events[-1] == {
        "event": "error",
        "code": "llm_unavailable",
        "detail": "Check that Ollama is running.",
    }
    fake_model.failures.clear()
    assert advance(client, session_id, {"kind": "start"})[-1]["event"] == "question"


def test_unknown_session_is_404(client: TestClient) -> None:
    start(client)
    assert client.get("/api/sessions/does-not-exist").status_code == 404
