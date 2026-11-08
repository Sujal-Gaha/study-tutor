import dataclasses
from typing import Any

import pytest
from conftest import TutorHarness
from langgraph.types import Command, StateSnapshot

from study_tutor.db.progress import QuestionScore, TopicResult
from study_tutor.errors import LLMOutputError
from study_tutor.tutor.graph import RECURSION_LIMIT
from study_tutor.tutor.schemas import MCQuestion, question_adapter


async def run(h: TutorHarness, graph_input: Any, thread: str) -> tuple[list[dict[str, Any]], StateSnapshot]:
    config: Any = {"configurable": {"thread_id": thread}, "recursion_limit": RECURSION_LIMIT}
    events: list[dict[str, Any]] = []
    async for part in h.graph.astream(
        graph_input, config, context=h.context, stream_mode=["custom", "updates"], version="v2"
    ):
        if part["type"] == "custom":
            events.append(part["data"])
    return events, await h.graph.aget_state(config)


def answer_for(question: dict[str, Any], correct: bool) -> dict[str, Any]:
    parsed = question_adapter.validate_python(question)
    if isinstance(parsed, MCQuestion):
        index = parsed.correct_index if correct else (parsed.correct_index + 1) % 4
        return {"kind": "mcq", "selected_index": index}
    return {"kind": "short", "text": "the correct idea" if correct else "no idea"}


async def drive(
    h: TutorHarness, *, correct: bool, decision: str = "continue", max_steps: int = 60
) -> tuple[list[dict[str, Any]], list[str], StateSnapshot]:
    session = await h.sessions.create(h.learner_id)
    graph_input: Any = {"learner_id": h.learner_id, "session_id": session.id, "topics_done": []}
    events: list[dict[str, Any]] = []
    prompts: list[str] = []
    for _ in range(max_steps):
        new_events, state = await run(h, graph_input, session.id)
        events += new_events
        if not state.next:
            return events, prompts, state
        prompt = state.interrupts[0].value
        prompts.append(prompt["event"])
        if prompt["event"] == "question":
            graph_input = Command(resume=answer_for(state.values["questions"][prompt["index"]], correct))
        else:
            graph_input = Command(resume={"action": decision})
    raise AssertionError("tutor graph did not terminate")


async def test_one_topic_then_finish(harness: TutorHarness) -> None:
    session = await harness.sessions.create(harness.learner_id)
    start = {"learner_id": harness.learner_id, "session_id": session.id, "topics_done": []}

    events, state = await run(harness, start, session.id)
    assert events[0]["event"] == "topic_started"
    assert events[0]["topic"]["title"] == "Variables"
    assert any(e["event"] == "lesson_delta" for e in events)
    assert state.interrupts[0].value["event"] == "question"
    assert "correct_index" not in state.interrupts[0].value["question"]

    for index in range(3):
        question = state.values["questions"][index]
        events, state = await run(harness, Command(resume=answer_for(question, True)), session.id)
        assert events[0]["event"] == "feedback" and events[0]["feedback"]["correct"]

    assert events[-1]["event"] == "topic_complete" and events[-1]["mastered"]
    assert state.interrupts[0].value == {
        "event": "decision",
        "completed_topic": "Variables",
        "next_topic": "Conditionals",
        "next_reason": "new",
    }

    events, state = await run(harness, Command(resume={"action": "finish"}), session.id)
    assert events == [{"event": "session_finished", "reason": "learner_finished"}]
    assert state.next == ()
    topic = (await harness.progress.list_topics(harness.learner_id))[0]
    assert topic.attempts == 1 and topic.mastered
    finished = await harness.sessions.get(harness.learner_id, session.id)
    assert finished is not None and finished.status == "finished"


async def test_topic_loop_terminates_at_session_limit(harness: TutorHarness) -> None:
    events, prompts, state = await drive(harness, correct=False)

    started = [e["topic"]["title"] for e in events if e["event"] == "topic_started"]
    assert started == ["Variables", "Conditionals"]
    assert prompts.count("question") == 6
    assert state.values["finished_reason"] == "session_limit"


async def test_topic_loop_terminates_when_all_caught_up(harness: TutorHarness) -> None:
    harness.context = dataclasses.replace(harness.context, max_topics_per_session=10)

    events, prompts, state = await drive(harness, correct=True)

    assert prompts.count("question") == 9
    assert prompts.count("decision") == 2
    assert state.values["finished_reason"] == "all_caught_up"
    assert events[-1] == {"event": "session_finished", "reason": "all_caught_up"}


async def test_review_adapts_to_past_results(harness: TutorHarness) -> None:
    await drive(harness, correct=False, decision="finish")
    harness.clock.advance(days=1)

    await drive(harness, correct=True, decision="finish")

    review = harness.model.lesson_requests[-1].topic
    assert (review.title, review.reason, review.is_review, review.difficulty) == (
        "Variables",
        "review_due",
        True,
        "intro",
    )
    assert review.misconceptions


async def test_continue_starts_the_topic_the_decision_promised(harness: TutorHarness) -> None:
    topics = await harness.progress.list_topics(harness.learner_id)
    loops = next(t for t in topics if t.title == "Loops")
    old_session = await harness.sessions.create(harness.learner_id)
    scores = tuple(QuestionScore(i, "mcq", 1.0) for i in range(3))
    await harness.progress.record_topic_result(
        harness.learner_id, TopicResult(old_session.id, loops.topic_id, scores, ())
    )
    await harness.sessions.mark_finished(harness.learner_id, old_session.id)
    session = await harness.sessions.create(harness.learner_id)
    graph_input: Any = {"learner_id": harness.learner_id, "session_id": session.id, "topics_done": []}
    _, state = await run(harness, graph_input, session.id)
    while state.interrupts[0].value["event"] == "question":
        question = state.values["questions"][state.interrupts[0].value["index"]]
        _, state = await run(harness, Command(resume=answer_for(question, True)), session.id)
    assert state.interrupts[0].value["next_topic"] == "Conditionals"

    harness.clock.advance(days=30)  # the Loops review falls due while the decision waits
    events, _ = await run(harness, Command(resume={"action": "continue"}), session.id)

    started = next(e for e in events if e["event"] == "topic_started")
    assert started["topic"]["title"] == "Conditionals"


async def test_quiz_failure_leaves_session_resumable(harness: TutorHarness) -> None:
    session = await harness.sessions.create(harness.learner_id)
    start = {"learner_id": harness.learner_id, "session_id": session.id, "topics_done": []}
    harness.model.failures["draft_quiz"] = LLMOutputError("bad quiz")

    with pytest.raises(LLMOutputError):
        await run(harness, start, session.id)
    config: Any = {"configurable": {"thread_id": session.id}}
    assert (await harness.graph.aget_state(config)).next == ("make_quiz",)

    harness.model.failures.clear()
    _, state = await run(harness, None, session.id)
    assert state.interrupts[0].value["event"] == "question"


def test_graph_diagram_lists_nodes(harness: TutorHarness) -> None:
    diagram = harness.graph.get_graph().draw_mermaid()
    for node in (
        "pick_topic",
        "retrieve",
        "teach",
        "make_quiz",
        "ask",
        "evaluate",
        "record_progress",
        "decide",
        "finish",
    ):
        assert node in diagram
