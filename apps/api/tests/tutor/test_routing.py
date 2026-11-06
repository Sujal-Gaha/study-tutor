from study_tutor.tutor.routing import (
    route_after_decide,
    route_after_evaluate,
    route_after_pick,
    route_after_record,
)
from study_tutor.tutor.state import TutorState


def test_route_after_pick() -> None:
    assert route_after_pick({"topic": {"topic_id": "T1"}}) == "retrieve"
    assert route_after_pick({"topic": None}) == "finish"


def test_route_after_evaluate_loops_over_questions() -> None:
    questions: list[dict[str, object]] = [{}, {}, {}]
    assert route_after_evaluate({"question_index": 1, "questions": questions}) == "ask"
    assert route_after_evaluate({"question_index": 3, "questions": questions}) == "record_progress"


def test_route_after_record() -> None:
    state: TutorState = {"next_topic": {"topic_id": "T2", "title": "Loops", "reason": "new"}}
    assert route_after_record(state) == "decide"
    assert route_after_record({"next_topic": None}) == "finish"


def test_route_after_decide() -> None:
    assert route_after_decide({"finish_requested": False}) == "pick_topic"
    assert route_after_decide({"finish_requested": True}) == "finish"
